// 星火 · 第 2 时代（青铜时代 · 城邦与商路）416×234 2.5D 像素视窗引擎
// 包含：
//  - 全部 24 张青铜地图（12 建成 + 12 张 1:1 对齐 _early 底图）与 4×4 Bayer 渐进合成器
//  - 全部 32 张手绘青铜像素建筑/奇观/货堆精灵（零程序方块建筑 + 严格 OCEAN_SAFE_SPRITES 守卫）
//  - 3 画布平移缩放 + 4×4 Bayer 径向像素溶解转场 SceneNav
//  - 23 物种真实精灵小人动画（陆行/飞行/游动/固着根系菌丝 + 9 大青铜岗位工具与粒子）
//  - 动态河港商船/深海洋流货运艇、四阶太阳阶梯塔/深海潮汐神殿奇观、五子场景全交互热点
//
// 接口契约（完全兼容 bronze_age.js）：
//   window.STARFIRE_BRONZE_SCENE = {
//     init, render, resize, enterZone, exitToOverview, getActiveZone, getZoneList,
//     spawnInteractiveHint, spawnInteractive, triggerZoneReveal,
//     resetProgressionTracker, getProgressionState, getDebugInfo, BRONZE_LAYOUTS
//   }
(function () {
  'use strict';

  const WORLD_W = 416;
  const WORLD_H = 234;
  const DATA = window.STARFIRE_BRONZE_DATA;

  // 4×4 Bayer 有序抖动矩阵（归一化 0..15/16，严格用于像素点光源、水下光束与渐进/溶解遮罩）
  const BAYER4 = [
    [ 0 / 16,  8 / 16,  2 / 16, 10 / 16],
    [12 / 16,  4 / 16, 14 / 16,  6 / 16],
    [ 3 / 16, 11 / 16,  1 / 16,  9 / 16],
    [15 / 16,  7 / 16, 13 / 16,  5 / 16]
  ];

  // =========================================================================
  // 1. 精确多区布局表 BRONZE_LAYOUTS（全部 12 张陆/海地图逐像素核验坐标）
  // =========================================================================
  const BRONZE_LAYOUTS = {
    map_bronze_overview_land: {
      key: 'map_bronze_overview_land',
      view: 'land',
      size: [416, 234],
      centerPos: [208, 118],
      zones: {
        acropolis: {
          id: 'acropolis', label: '城邦王庭', x: 208, y: 114, r: 42,
          badge: [208, 150], focus: [208, 114, 1.8],
          wonderPos: [208, 86],
          libraryPos: [168, 82],
          templePos: [248, 82],
          bankPos: [146, 112],
          marketPos: [270, 112],
          theatrePos: [208, 146],
          houseSlots: [
            [176, 102], [240, 102], [176, 132], [240, 132],
            [148, 138], [268, 138]
          ]
        },
        foundry: {
          id: 'foundry', label: '青铜铸坊', x: 98, y: 72, r: 38,
          badge: [98, 94], focus: [98, 72, 1.8],
          foundryPos: [84, 62],
          kilnPos: [122, 60],
          furnacePos: [104, 44],
          textilePos: [62, 74],
          ingotsPos: [106, 78]
        },
        farmland: {
          id: 'farmland', label: '灌溉良田', x: 96, y: 166, r: 38,
          badge: [96, 194], focus: [96, 166, 1.8],
          granaryPos: [44, 154],
          fieldBounds: [20, 148, 156, 220]
        },
        frontier: {
          id: 'frontier', label: '铜锡矿堡', x: 320, y: 70, r: 38,
          badge: [320, 96], focus: [320, 70, 1.8],
          minePos: [358, 66],
          barracksPos: [306, 80],
          wallPos: [274, 88],
          oreGlints: [[306, 44], [342, 54], [382, 52]]
        },
        harbor: {
          id: 'harbor', label: '河港商栈', x: 320, y: 166, r: 38,
          badge: [320, 194], focus: [320, 166, 1.8],
          wharfPos: [314, 166],
          cratesPos: [286, 174],
          spyPos: [348, 150],
          shipPath: [[408, 144], [364, 162], [336, 188], [292, 218]]
        }
      },
      roads: {
        foundry:  [[208, 118], [166, 98],  [132, 78],  [98, 66]],
        farmland: [[208, 118], [174, 134], [140, 154], [100, 168]],
        frontier: [[208, 118], [250, 102], [286, 86],  [320, 74]],
        harbor:   [[208, 118], [248, 136], [284, 154], [312, 168]]
      }
    },

    map_bronze_overview_ocean: {
      key: 'map_bronze_overview_ocean',
      view: 'underwater',
      size: [416, 234],
      centerPos: [208, 116],
      ventPos: [208, 115],
      zones: {
        acropolis: {
          id: 'acropolis', label: '礁邦王庭', x: 208, y: 114, r: 42,
          badge: [208, 150], focus: [208, 114, 1.8],
          wonderPos: [208, 86],
          libraryPos: [168, 82],
          templePos: [248, 82],
          bankPos: [146, 112],
          marketPos: [270, 112],
          theatrePos: [208, 146],
          houseSlots: [
            [176, 102], [240, 102], [176, 132], [240, 132],
            [148, 138], [268, 138]
          ]
        },
        foundry: {
          id: 'foundry', label: '热泉铸造区', x: 98, y: 72, r: 38,
          badge: [98, 94], focus: [98, 72, 1.8],
          foundryPos: [88, 66],
          kilnPos: [126, 62],
          furnacePos: [106, 46],
          textilePos: [64, 78],
          ingotsPos: [106, 82]
        },
        farmland: {
          id: 'farmland', label: '潮汐藻庄', x: 96, y: 166, r: 38,
          badge: [96, 194], focus: [96, 166, 1.8],
          granaryPos: [44, 154],
          fieldBounds: [18, 146, 162, 220]
        },
        frontier: {
          id: 'frontier', label: '海岭矿堡', x: 320, y: 70, r: 38,
          badge: [320, 96], focus: [320, 70, 1.8],
          minePos: [358, 66],
          barracksPos: [306, 80],
          wallPos: [274, 88],
          oreGlints: [[306, 44], [342, 54], [382, 52]]
        },
        harbor: {
          id: 'harbor', label: '洋流商栈', x: 320, y: 166, r: 38,
          badge: [320, 194], focus: [320, 166, 1.8],
          wharfPos: [310, 174],
          cratesPos: [284, 182],
          spyPos: [346, 154],
          shipPath: [[406, 146], [362, 166], [338, 196], [296, 222]]
        }
      },
      roads: {
        foundry:  [[208, 118], [164, 98],  [128, 80],  [98, 68]],
        farmland: [[208, 118], [174, 134], [138, 156], [100, 170]],
        frontier: [[208, 118], [250, 102], [286, 86],  [320, 74]],
        harbor:   [[208, 118], [248, 138], [282, 160], [308, 176]]
      }
    },

    map_bronze_acropolis: {
      key: 'map_bronze_acropolis',
      view: 'land',
      size: [416, 234],
      centerPos: [208, 118],
      wonderPos: [208, 66],
      libraryPos: [98, 72],
      templePos: [338, 72],
      bankPos: [84, 130],
      marketPos: [332, 140],
      theatrePos: [208, 206],
      houseSlots: [
        [148, 104], [268, 104], [146, 168], [270, 168],
        [100, 178], [372, 172]
      ],
      guardPatrol: [[336, 184], [304, 194], [278, 206], [356, 206]],
      raidPos: [334, 184]
    },

    map_bronze_acropolis_ocean: {
      key: 'map_bronze_acropolis_ocean',
      view: 'underwater',
      size: [416, 234],
      centerPos: [208, 118],
      wonderPos: [208, 66],
      libraryPos: [98, 72],
      templePos: [340, 70],
      bankPos: [102, 122],
      marketPos: [318, 142],
      theatrePos: [208, 198],
      houseSlots: [
        [150, 104], [266, 104], [146, 168], [270, 168],
        [56, 146], [372, 164]
      ],
      guardPatrol: [[334, 184], [302, 196], [276, 206], [356, 204]],
      raidPos: [334, 184]
    },

    map_bronze_foundry: {
      key: 'map_bronze_foundry',
      view: 'land',
      size: [416, 234],
      foundryPos: [100, 134],
      kilnPos: [318, 134],
      furnacePos: [208, 78],
      textilePos: [100, 198],
      ingotSlots: [[208, 194], [228, 198], [208, 134]],
      workerZone: [154, 96, 262, 152]
    },

    map_bronze_foundry_ocean: {
      key: 'map_bronze_foundry_ocean',
      view: 'underwater',
      size: [416, 234],
      foundryPos: [138, 122],
      kilnPos: [312, 122],
      furnacePos: [216, 82],
      textilePos: [112, 186],
      ingotSlots: [[234, 174], [250, 164]],
      workerZone: [164, 102, 266, 148]
    },

    map_bronze_farmland: {
      key: 'map_bronze_farmland',
      view: 'land',
      size: [416, 234],
      storagePad: { id: 'check_granary', x: 102, y: 66, footY: 82, r: 30, steps: [102, 98] },
      sluiceGate: { id: 'tend_canal', x: 357, y: 116, r: 28 },
      cropPlots: [
        { id: 'plot_1', row: 0, col: 0, x: 152, y: 42,  w: 50, h: 52, cx: 177, cy: 68 },
        { id: 'plot_2', row: 0, col: 1, x: 206, y: 42,  w: 50, h: 52, cx: 231, cy: 68 },
        { id: 'plot_3', row: 0, col: 2, x: 260, y: 42,  w: 54, h: 52, cx: 287, cy: 68 },
        { id: 'plot_4', row: 1, col: 0, x: 62,  y: 132, w: 80, h: 58, cx: 102, cy: 161 },
        { id: 'plot_5', row: 1, col: 1, x: 146, y: 132, w: 78, h: 58, cx: 185, cy: 161 },
        { id: 'plot_6', row: 1, col: 2, x: 228, y: 132, w: 82, h: 58, cx: 269, cy: 161 }
      ],
      canalPath: [[316, 0], [340, 32], [358, 66], [357, 116], [354, 152], [332, 190], [282, 234]],
      workerZone: [64, 104, 316, 126]
    },

    map_bronze_harbor: {
      key: 'map_bronze_harbor',
      view: 'land',
      size: [416, 234],
      wharfPos: [236, 98],
      spyPos: [298, 86],
      crateSlots: [[138, 134], [172, 144], [174, 110]],
      dockPoint: [290, 174],
      shipPath: [[412, 128], [358, 156], [312, 184], [244, 206], [164, 226]],
      workerZone: [130, 96, 286, 142],
      raidPos: [212, 124]
    },

    map_bronze_harbor_ocean: {
      key: 'map_bronze_harbor_ocean',
      view: 'underwater',
      size: [416, 234],
      wharfPos: [232, 98],
      spyPos: [276, 80],
      crateSlots: [[138, 122], [166, 134], [176, 100]],
      dockPoint: [274, 174],
      shipPath: [[408, 120], [346, 148], [284, 176], [218, 204], [116, 222]],
      workerZone: [136, 94, 266, 132],
      raidPos: [208, 120]
    },

    map_bronze_frontier: {
      key: 'map_bronze_frontier',
      view: 'land',
      size: [416, 234],
      copperVein: { x: 80, y: 62, r: 30, glints: [[48, 72], [74, 62], [96, 50], [108, 44]] },
      tinVein: { x: 226, y: 56, r: 30, glints: [[196, 68], [224, 56], [254, 42], [276, 30]] },
      minePos: [342, 96],
      barracksPos: [98, 174],
      wallPos: [284, 192],
      wallPos2: [350, 174],
      raidPos: [216, 154],
      workerZone: [148, 132, 284, 184]
    },

    map_bronze_frontier_ocean: {
      key: 'map_bronze_frontier_ocean',
      view: 'underwater',
      size: [416, 234],
      copperVein: { x: 80, y: 62, r: 30, glints: [[48, 72], [74, 62], [96, 50], [108, 44]] },
      tinVein: { x: 226, y: 56, r: 30, glints: [[196, 68], [224, 56], [254, 42], [276, 30]] },
      minePos: [342, 96],
      barracksPos: [101, 178],
      wallPos: [302, 188],
      wallPos2: [358, 174],
      raidPos: [216, 154],
      workerZone: [148, 132, 284, 184]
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
  let lastEarlyKey = '';
  let lastRenderedBuildingSprites = [];
  let lastRenderedEntitySprites = [];
  let activeSpriteTracker = null;
  let activeEntitySpriteTracker = null;
  let lastSeasonWeights = { spring: 1, summer: 0, autumn: 0, winter: 0, cozyGlow: 0 };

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
    zoneY: 114,
    savedCam: { u: 208, v: 117, zoom: 1.0 }
  };

  let pointerWorld = { x: -999, y: -999, inside: false };
  let hoveredTarget = null;
  let lastHoverKey = '';

  // 图片与渐进底图像素缓存
  const imgCache = {};
  const mapPixelCache = {};
  const progCanvasCache = {};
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
    farmPlots: BRONZE_LAYOUTS.map_bronze_farmland.cropPlots.map((p, idx) => ({
      id: p.id,
      growth: [0.95, 0.78, 0.91, 0.96, 0.68, 0.52][idx % 6],
      harvestFlash: 0
    })),
    farmPest: { active: false, plotIdx: 0, timer: 0, cooldown: 16 },
    canalSplash: 0,
    granaryFlash: 0,
    wonderPulse: 0,
    taxFlash: 0,
    marketFlash: 0,
    festivalFlash: 0,
    foundryFlare: 0,
    kilnFlash: 0,
    wharfFlash: 0,
    spyFlash: 0,
    oreFlash: 0,
    drillFlash: 0,
    wallFlash: 0,
    raidHitFlash: 0,
    ships: [
      { u: 0.42, dir: 1, pause: 0, boost: 0, seed: 0.4, x: 312, y: 184, flipX: true },
      { u: 0.82, dir: -1, pause: 0, boost: 0, seed: 2.3, x: 224, y: 204, flipX: false }
    ],
    caravans: [
      { u: 0.28, dir: 1, pause: 0, route: 'harbor', x: 260, y: 142, flipX: false, dustTimer: 0.2 },
      { u: 0.65, dir: -1, pause: 0, route: 'acropolis', x: 245, y: 138, flipX: true, dustTimer: 0.35 }
    ],
    wildlife: [
      { kind: 'bird', x: 64, y: 36, vx: 13.5, vy: 1.8, phase: 0.4 },
      { kind: 'bird', x: 248, y: 52, vx: 11.2, vy: -1.2, phase: 2.1 },
      { kind: 'fish', x: 96, y: 144, vx: 15.0, vy: 2.0, phase: 0.8 },
      { kind: 'fish', x: 294, y: 178, vx: -13.0, vy: -1.5, phase: 3.0 },
      { kind: 'jelly', x: 74, y: 78, vx: 3.4, vy: -2.2, phase: 1.2 },
      { kind: 'jelly', x: 344, y: 112, vx: -2.8, vy: -1.8, phase: 4.1 }
    ]
  };

  const overviewVillagers = [];
  const subVillagers = { acropolis: [], foundry: [], farmland: [], harbor: [], frontier: [] };
  let villagerIdSeq = 1;

  // =========================================================================
  // 3. 基础工具、连续四季余弦插值、布局获取与地图加载
  // =========================================================================
  function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }
  function easeInCubic(t) { return t * t * t; }
  function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }
  function easeInOutQuad(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

  // 连续四季平滑余弦权重（0.0 -> 4.0，春夏秋冬平滑过渡，总和恒为 1.0）
  function computeSeasonWeights(viewData) {
    let p = 0.5;
    if (viewData && typeof viewData.seasonProgress === 'number' && isFinite(viewData.seasonProgress)) {
      p = ((viewData.seasonProgress % 4) + 4) % 4;
    } else if (viewData && viewData.season && viewData.season.id) {
      const idxMap = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      p = idxMap[viewData.season.id] !== undefined ? idxMap[viewData.season.id] : 0.5;
    }
    const cosW = (center) => {
      let d = Math.abs(p - center);
      if (d > 2) d = 4 - d;
      return d < 1 ? 0.5 * (1 + Math.cos(d * Math.PI)) : 0;
    };
    const spring = cosW(0.5);
    const summer = cosW(1.5);
    const autumn = cosW(2.5);
    const winter = cosW(3.5);
    const cozyGlow = clamp01(winter * 0.92 + autumn * 0.34);
    return { progress: p, spring, summer, autumn, winter, cozyGlow };
  }

  function isZoneOpen(zoneId, state) {
    if (DATA && DATA.isZoneUnlocked) return DATA.isZoneUnlocked(zoneId, state);
    if (!zoneId || zoneId === 'overview' || zoneId === 'acropolis' || zoneId === 'foundry') return true;
    const techs = (state && state.techs) || {};
    if (zoneId === 'farmland') return !!techs.bronze_plough;
    if (zoneId === 'frontier') return !!techs.bronze_levy;
    if (zoneId === 'harbor') return !!techs.river_wharf;
    return false;
  }

  function getFarmlandActivePlots(state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    if (!techs.bronze_plough) return 0;
    return Math.min(6, Math.max(1, 1 + (b.irrigated_estate || 0)));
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

  function getOverviewLayout(profile) {
    return (profile && profile.isAquatic)
      ? BRONZE_LAYOUTS.map_bronze_overview_ocean
      : BRONZE_LAYOUTS.map_bronze_overview_land;
  }

  function getSubLayout(zoneId, isOcean) {
    if (zoneId === 'acropolis') return isOcean ? BRONZE_LAYOUTS.map_bronze_acropolis_ocean : BRONZE_LAYOUTS.map_bronze_acropolis;
    if (zoneId === 'foundry') return isOcean ? BRONZE_LAYOUTS.map_bronze_foundry_ocean : BRONZE_LAYOUTS.map_bronze_foundry;
    if (zoneId === 'farmland') return BRONZE_LAYOUTS.map_bronze_farmland;
    if (zoneId === 'harbor') return isOcean ? BRONZE_LAYOUTS.map_bronze_harbor_ocean : BRONZE_LAYOUTS.map_bronze_harbor;
    if (zoneId === 'frontier') return isOcean ? BRONZE_LAYOUTS.map_bronze_frontier_ocean : BRONZE_LAYOUTS.map_bronze_frontier;
    return BRONZE_LAYOUTS.map_bronze_acropolis;
  }

  function resolveMapImage(zoneId, profile) {
    const isOcean = !!(profile && profile.isAquatic);
    let dedicatedKeys = [];
    let fallbackKeys = [];

    if (zoneId === 'overview') {
      dedicatedKeys = isOcean ? ['map_bronze_overview_ocean'] : ['map_bronze_overview_land'];
      fallbackKeys = isOcean ? ['map_ocean_den', 'map_ord_cephalopod_reef'] : ['map_ceno_grassland'];
    } else if (zoneId === 'acropolis') {
      dedicatedKeys = isOcean ? ['map_bronze_acropolis_ocean'] : ['map_bronze_acropolis'];
      fallbackKeys = isOcean ? ['map_bronze_overview_ocean', 'map_ocean_den'] : ['map_bronze_overview_land', 'map_ceno_grassland'];
    } else if (zoneId === 'foundry') {
      dedicatedKeys = isOcean ? ['map_bronze_foundry_ocean'] : ['map_bronze_foundry'];
      fallbackKeys = isOcean ? ['map_bronze_overview_ocean', 'map_ep1_hadean'] : ['map_bronze_overview_land', 'map_perm_basin'];
    } else if (zoneId === 'farmland') {
      dedicatedKeys = isOcean ? ['map_bronze_farmland_ocean'] : ['map_bronze_farmland'];
      fallbackKeys = isOcean ? ['map_bronze_overview_ocean', 'map_kelp_forest'] : ['map_bronze_overview_land', 'map_early_land'];
    } else if (zoneId === 'harbor') {
      dedicatedKeys = isOcean ? ['map_bronze_harbor_ocean'] : ['map_bronze_harbor'];
      fallbackKeys = isOcean ? ['map_bronze_overview_ocean', 'map_ord_cephalopod_reef'] : ['map_bronze_overview_land', 'map_ceno_coast'];
    } else if (zoneId === 'frontier') {
      dedicatedKeys = isOcean ? ['map_bronze_frontier_ocean'] : ['map_bronze_frontier'];
      fallbackKeys = isOcean ? ['map_bronze_overview_ocean', 'map_ep1_hadean'] : ['map_bronze_overview_land', 'map_perm_basin'];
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
  // 3B. 4×4 Bayer 渐进地图合成器（*_early 荒坪底图 -> 随科技/建筑渐进揭示建成石台、道路与水渠）
  // =========================================================================
  function computeZoneProgression(zoneId, state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    const ws = (state && state.wonderStage) || 0;

    if (zoneId === 'overview') {
      const flags = {
        acropolis: (b.mudbrick_house || 0) >= 3 || (b.courtyard_villa || 0) > 0 || (b.market_plaza || 0) > 0 ||
          (b.scribe_library || 0) > 0 || (b.treasury_bank || 0) > 0 || (b.amphitheatre || 0) > 0 ||
          (b.sun_temple || 0) > 0 || !!techs.city_charter || !!techs.brick_firing || !!techs.ziggurat_blueprint || ws > 0,
        foundry: (b.bronze_foundry || 0) > 0 || (b.brick_kiln || 0) > 0 || (b.textile_hall || 0) > 0 ||
          (b.high_furnace || 0) > 0 || !!techs.bronze_smelting,
        farmland: isZoneOpen('farmland', state),
        frontier: isZoneOpen('frontier', state),
        harbor: isZoneOpen('harbor', state)
      };
      return {
        flags,
        sig: `ac:${flags.acropolis ? 1 : 0}|fn:${flags.foundry ? 1 : 0}|fm:${flags.farmland ? 1 : 0}|fr:${flags.frontier ? 1 : 0}|hb:${flags.harbor ? 1 : 0}`
      };
    }
    if (zoneId === 'acropolis') {
      const flags = {
        plaza: (b.mudbrick_house || 0) >= 3 || (b.courtyard_villa || 0) > 0 || (b.market_plaza || 0) > 0 ||
          (b.scribe_library || 0) > 0 || (b.treasury_bank || 0) > 0 || !!techs.city_charter || !!techs.brick_firing,
        wonderPad: !!techs.ziggurat_blueprint || ws >= 1,
        templePad: !!techs.solar_priesthood || (b.sun_temple || 0) > 0 || (b.scribe_library || 0) > 0,
        westPad: (b.treasury_bank || 0) > 0 || !!techs.royal_vault || !!techs.tax_law,
        eastPad: (b.market_plaza || 0) > 0 || !!techs.agora_market,
        southPad: (b.amphitheatre || 0) > 0 || !!techs.civic_theatre
      };
      return {
        flags,
        sig: `pl:${flags.plaza ? 1 : 0}|wp:${flags.wonderPad ? 1 : 0}|tp:${flags.templePad ? 1 : 0}|w:${flags.westPad ? 1 : 0}|e:${flags.eastPad ? 1 : 0}|s:${flags.southPad ? 1 : 0}`
      };
    }
    if (zoneId === 'foundry') {
      const flags = {
        foundryPad: (b.bronze_foundry || 0) > 0 || !!techs.bronze_smelting,
        kilnPad: (b.brick_kiln || 0) > 0 || !!techs.brick_firing,
        textilePad: (b.textile_hall || 0) > 0 || !!techs.loom_weaving,
        furnacePad: (b.high_furnace || 0) > 0 || !!techs.twin_bellows
      };
      return {
        flags,
        sig: `f:${flags.foundryPad ? 1 : 0}|k:${flags.kilnPad ? 1 : 0}|t:${flags.textilePad ? 1 : 0}|hf:${flags.furnacePad ? 1 : 0}`
      };
    }
    if (zoneId === 'farmland') {
      const flags = {
        plots: getFarmlandActivePlots(state),
        granary: (b.silo_granary || 0) > 0,
        aqueduct: !!techs.stone_aqueduct || (b.irrigated_estate || 0) >= 2
      };
      return {
        flags,
        sig: `p:${flags.plots}|g:${flags.granary ? 1 : 0}|a:${flags.aqueduct ? 1 : 0}`
      };
    }
    if (zoneId === 'harbor') {
      const flags = {
        quay: !!techs.river_wharf || (b.harbor_wharf || 0) > 0,
        piers: !!techs.trade_routes || (b.harbor_wharf || 0) >= 2,
        spy: (b.spy_guild || 0) > 0 || !!techs.diplomatic_spies
      };
      return {
        flags,
        sig: `q:${flags.quay ? 1 : 0}|pi:${flags.piers ? 1 : 0}|sp:${flags.spy ? 1 : 0}`
      };
    }
    if (zoneId === 'frontier') {
      const flags = {
        veins: !!techs.tin_prospecting || (b.copper_tin_mine || 0) > 0,
        mine: (b.copper_tin_mine || 0) > 0,
        barracks: !!techs.bronze_levy || (b.bronze_barracks || 0) > 0,
        wall: (b.city_wall || 0) > 0 || !!techs.city_fortification
      };
      return {
        flags,
        sig: `v:${flags.veins ? 1 : 0}|m:${flags.mine ? 1 : 0}|b:${flags.barracks ? 1 : 0}|w:${flags.wall ? 1 : 0}`
      };
    }
    return { flags: {}, sig: '' };
  }

  function getProgressionState(state) {
    const st = state || lastState || {};
    const unlockedZones = {
      acropolis: isZoneOpen('acropolis', st),
      foundry: isZoneOpen('foundry', st),
      farmland: isZoneOpen('farmland', st),
      frontier: isZoneOpen('frontier', st),
      harbor: isZoneOpen('harbor', st)
    };
    const zones = {};
    for (const zid of ['overview', 'acropolis', 'foundry', 'farmland', 'harbor', 'frontier']) {
      zones[zid] = computeZoneProgression(zid, st);
    }
    return {
      activeZone,
      unlockedZones,
      compositorActive: lastBgComposited,
      earlyKey: lastEarlyKey,
      wildKey: lastEarlyKey,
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
    const pax = x - ax, pay = y - ay;
    const bax = bx - ax, bay = by - ay;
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
      if (flags.acropolis) {
        d = Math.min(d,
          sdEllipse(x, y, 208, 118, 70, 40),
          sdCapsule(x, y, 208, 0, 208, 92, 15),
          sdCapsule(x, y, 0, 118, 148, 118, 12),
          sdCapsule(x, y, 268, 118, 416, 118, 12)
        );
      }
      if (flags.foundry) {
        d = Math.min(d,
          sdEllipse(x, y, 96, 56, 78, 48),
          sdCapsule(x, y, 126, 76, 174, 102, 16)
        );
      }
      if (flags.farmland) {
        d = Math.min(d,
          sdRoundRect(x, y, 2, 126, 184, 232, 14),
          sdCapsule(x, y, 134, 152, 178, 132, 16)
        );
      }
      if (flags.frontier) {
        d = Math.min(d,
          sdRoundRect(x, y, 238, 4, 414, 108, 12),
          sdCapsule(x, y, 246, 98, 298, 78, 18)
        );
      }
      if (flags.harbor) {
        d = Math.min(d,
          sdRoundRect(x, y, 250, 126, 414, 232, 14),
          sdCapsule(x, y, 242, 134, 308, 176, 18)
        );
      }
    } else if (zoneId === 'acropolis') {
      if (flags.plaza) {
        d = Math.min(d,
          sdEllipse(x, y, 208, 122, 92, 62),
          sdCapsule(x, y, 260, 152, 414, 234, 28)
        );
      }
      if (flags.wonderPad) {
        d = Math.min(d, sdRoundRect(x, y, 138, 2, 278, 86, 8));
      }
      if (flags.templePad) {
        d = Math.min(d, sdEllipse(x, y, 338, 58, 52, 38));
      }
      if (flags.westPad) {
        d = Math.min(d, sdRoundRect(x, y, 40, 62, 138, 148, 12));
      }
      if (flags.eastPad) {
        d = Math.min(d, sdRoundRect(x, y, 282, 84, 374, 166, 12));
      }
      if (flags.southPad) {
        d = Math.min(d, sdRoundRect(x, y, 132, 162, 284, 234, 12));
      }
    } else if (zoneId === 'foundry') {
      if (flags.foundryPad) {
        d = Math.min(d,
          sdRoundRect(x, y, 48, 88, 268, 156, 10),
          sdCapsule(x, y, 154, 42, 154, 224, 12)
        );
      }
      if (flags.kilnPad) {
        d = Math.min(d,
          sdRoundRect(x, y, 264, 88, 372, 156, 10),
          sdRoundRect(x, y, 154, 148, 276, 214, 10),
          sdCapsule(x, y, 264, 42, 264, 224, 12)
        );
      }
      if (flags.textilePad) {
        d = Math.min(d, sdRoundRect(x, y, 48, 150, 158, 214, 10));
      }
      if (flags.furnacePad) {
        d = Math.min(d,
          sdRoundRect(x, y, 154, 14, 272, 96, 10),
          sdRoundRect(x, y, 36, 4, 380, 44, 8)
        );
      }
    } else if (zoneId === 'farmland') {
      const plots = BRONZE_LAYOUTS.map_bronze_farmland.cropPlots;
      const activeN = flags.plots || 0;
      let maxCorridorX = 0;
      for (let i = 0; i < activeN && i < plots.length; i++) {
        const p = plots[i];
        d = Math.min(d, sdRoundRect(x, y, p.x - 8, p.y - 8, p.x + p.w + 8, p.y + p.h + 8, 6));
        if (p.x + p.w + 6 > maxCorridorX) maxCorridorX = p.x + p.w + 6;
      }
      if (activeN > 0) {
        const corrEnd = flags.aqueduct ? 334 : Math.max(210, maxCorridorX);
        d = Math.min(d, sdRoundRect(x, y, 0, 108, corrEnd, 122, 3));
      }
      if (flags.granary) {
        d = Math.min(d,
          sdRoundRect(x, y, 48, 26, 152, 106, 14),
          sdRoundRect(x, y, 8, 6, 158, 106, 10),
          sdRoundRect(x, y, 8, 118, 52, 224, 10),
          sdRoundRect(x, y, 12, 196, 152, 228, 8)
        );
      }
      if (flags.aqueduct) {
        d = Math.min(d,
          sdRoundRect(x, y, 316, 84, 398, 148, 12),
          sdCapsule(x, y, 326, 8, 358, 92, 18),
          sdCapsule(x, y, 356, 136, 286, 230, 18)
        );
      }
    } else if (zoneId === 'harbor') {
      if (flags.quay) {
        d = Math.min(d,
          sdCapsule(x, y, 116, 134, 294, 72, 48),
          sdCapsule(x, y, 158, 14, 236, 62, 26)
        );
      }
      if (flags.piers) {
        d = Math.min(d,
          sdCapsule(x, y, 240, 134, 320, 174, 24),
          sdCapsule(x, y, 280, 82, 352, 116, 22),
          sdCapsule(x, y, 144, 154, 214, 188, 22)
        );
      }
      if (flags.spy) {
        d = Math.min(d, sdEllipse(x, y, 296, 78, 48, 36));
      }
    } else if (zoneId === 'frontier') {
      if (flags.veins) {
        d = Math.min(d,
          sdRoundRect(x, y, 18, 32, 120, 92, 10),
          sdRoundRect(x, y, 166, 14, 302, 86, 10)
        );
      }
      if (flags.mine) {
        d = Math.min(d, sdRoundRect(x, y, 254, 56, 416, 140, 12));
      }
      if (flags.barracks) {
        d = Math.min(d, sdRoundRect(x, y, 44, 132, 160, 204, 12));
      }
      if (flags.wall) {
        d = Math.min(d,
          sdRoundRect(x, y, 206, 148, 416, 234, 14),
          sdCapsule(x, y, 156, 188, 250, 188, 26)
        );
      }
    }
    return d;
  }

  function composeProgressiveMap(entry, zoneId, builtU32, earlyU32, prog) {
    const out = entry.u32;
    const flags = prog.flags;
    const feather = 5.5;
    out.set(earlyU32);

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
    if (zoneId && zoneId !== 'overview') {
      spawnBayerRevealSparkles(zoneId, WORLD_W * 0.5, WORLD_H * 0.45, isOcean);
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
      if (!prev.acropolis && cur.acropolis) spawnBayerRevealSparkles('overview', ovLayout.zones.acropolis.x, ovLayout.zones.acropolis.y, isOcean);
      if (!prev.foundry && cur.foundry) spawnBayerRevealSparkles('overview', ovLayout.zones.foundry.x, ovLayout.zones.foundry.y, isOcean);
      if (!prev.farmland && cur.farmland) spawnBayerRevealSparkles('overview', ovLayout.zones.farmland.x, ovLayout.zones.farmland.y, isOcean);
      if (!prev.frontier && cur.frontier) spawnBayerRevealSparkles('overview', ovLayout.zones.frontier.x, ovLayout.zones.frontier.y, isOcean);
      if (!prev.harbor && cur.harbor) spawnBayerRevealSparkles('overview', ovLayout.zones.harbor.x, ovLayout.zones.harbor.y, isOcean);
    } else if (zoneId === 'acropolis') {
      const L = getSubLayout('acropolis', isOcean);
      if (!prev.plaza && cur.plaza) spawnBayerRevealSparkles('acropolis', L.centerPos[0], L.centerPos[1], isOcean);
      if (!prev.wonderPad && cur.wonderPad) spawnBayerRevealSparkles('acropolis', L.wonderPos[0], L.wonderPos[1], isOcean);
      if (!prev.templePad && cur.templePad) spawnBayerRevealSparkles('acropolis', L.templePos[0], L.templePos[1], isOcean);
      if (!prev.westPad && cur.westPad) spawnBayerRevealSparkles('acropolis', L.bankPos[0], L.bankPos[1], isOcean);
      if (!prev.eastPad && cur.eastPad) spawnBayerRevealSparkles('acropolis', L.marketPos[0], L.marketPos[1], isOcean);
      if (!prev.southPad && cur.southPad) spawnBayerRevealSparkles('acropolis', L.theatrePos[0], L.theatrePos[1], isOcean);
    } else if (zoneId === 'foundry') {
      const L = getSubLayout('foundry', isOcean);
      if (!prev.foundryPad && cur.foundryPad) spawnBayerRevealSparkles('foundry', L.foundryPos[0], L.foundryPos[1], isOcean);
      if (!prev.kilnPad && cur.kilnPad) spawnBayerRevealSparkles('foundry', L.kilnPos[0], L.kilnPos[1], isOcean);
      if (!prev.textilePad && cur.textilePad) spawnBayerRevealSparkles('foundry', L.textilePos[0], L.textilePos[1], isOcean);
      if (!prev.furnacePad && cur.furnacePad) spawnBayerRevealSparkles('foundry', L.furnacePos[0], L.furnacePos[1], isOcean);
    } else if (zoneId === 'farmland') {
      const L = BRONZE_LAYOUTS.map_bronze_farmland;
      if ((cur.plots || 0) > (prev.plots || 0)) {
        for (let i = (prev.plots || 0); i < cur.plots && i < L.cropPlots.length; i++) {
          spawnBayerRevealSparkles('farmland', L.cropPlots[i].cx, L.cropPlots[i].cy, isOcean);
        }
      }
      if (!prev.granary && cur.granary) spawnBayerRevealSparkles('farmland', L.storagePad.x, L.storagePad.y, isOcean);
      if (!prev.aqueduct && cur.aqueduct) spawnBayerRevealSparkles('farmland', L.sluiceGate.x, L.sluiceGate.y, isOcean);
    } else if (zoneId === 'harbor') {
      const L = getSubLayout('harbor', isOcean);
      if (!prev.quay && cur.quay) spawnBayerRevealSparkles('harbor', L.wharfPos[0], L.wharfPos[1], isOcean);
      if (!prev.piers && cur.piers) spawnBayerRevealSparkles('harbor', L.dockPoint[0], L.dockPoint[1], isOcean);
      if (!prev.spy && cur.spy) spawnBayerRevealSparkles('harbor', L.spyPos[0], L.spyPos[1], isOcean);
    } else if (zoneId === 'frontier') {
      const L = getSubLayout('frontier', isOcean);
      if (!prev.veins && cur.veins) {
        spawnBayerRevealSparkles('frontier', L.copperVein.x, L.copperVein.y, isOcean);
        spawnBayerRevealSparkles('frontier', L.tinVein.x, L.tinVein.y, isOcean);
      }
      if (!prev.mine && cur.mine) spawnBayerRevealSparkles('frontier', L.minePos[0], L.minePos[1], isOcean);
      if (!prev.barracks && cur.barracks) spawnBayerRevealSparkles('frontier', L.barracksPos[0], L.barracksPos[1], isOcean);
      if (!prev.wall && cur.wall) spawnBayerRevealSparkles('frontier', L.wallPos[0], L.wallPos[1], isOcean);
    }
    prevProgressionFlags[zoneId] = { ...cur };
  }

  function getProgressiveMapCanvas(zoneId, state, profile, bg) {
    if (!bg || !bg.isDedicated || !isImgReady(bg.img)) {
      return { source: bg && bg.img ? bg.img : null, composited: false, earlyKey: '' };
    }
    const earlyKey = bg.key + '_early';
    const earlyImg = getImageByKey(earlyKey);
    if (!isImgReady(earlyImg)) {
      return { source: bg.img, composited: false, earlyKey: '' };
    }

    const builtU32 = getImagePixels(bg.key, bg.img);
    const earlyU32 = getImagePixels(earlyKey, earlyImg);
    if (!builtU32 || !earlyU32) {
      return { source: bg.img, composited: false, earlyKey: '' };
    }

    const prog = computeZoneProgression(zoneId, state);
    const builtUrl = bg.img._manifestUrl || bg.img.src || '';
    const earlyUrl = earlyImg._manifestUrl || earlyImg.src || '';
    const fullSig = `${bg.key}@${builtUrl}|${earlyKey}@${earlyUrl}|${prog.sig}`;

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
      composeProgressiveMap(entry, zoneId, builtU32, earlyU32, prog);
      entry.sig = fullSig;
    }
    return { source: entry.canvas, composited: true, earlyKey };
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
  // 4. 像素美术基元、Bayer 点光源与粒子系统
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

  function drawPixelOval(ctx, cx, cy, rx, ry, fill, hi, shade, border = '#261e15') {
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
        const hiW = Math.max(1, Math.round(span * 1.1));
        ctx.fillStyle = hi;
        ctx.fillRect(ix - span + 1, iy + dy, hiW, 1);
      }
    }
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

  function drawBayerSunbeams(ctx, t, intensity = 0.24, color = 'rgba(204, 251, 241, 0.36)') {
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

  function drawCrispSpritePx(ctx, img, cx, cy, w, h, flipX = false, alpha = 1, scaleX = 1, scaleY = 1) {
    if (!isImgReady(img)) return;
    const dw = Math.max(4, Math.round(w * scaleX));
    const dh = Math.max(4, Math.round(h * scaleY));
    const baseH = Math.max(4, Math.round(h));
    // 脚底对齐，确保挤压拉伸（squash & stretch）立足地面不漂浮
    const topY = Math.round(cy + baseH * 0.5 - dh);
    ctx.save();
    if (alpha < 1) ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    if (flipX) {
      ctx.translate(Math.round(cx), topY);
      ctx.scale(-1, 1);
      ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
    } else {
      ctx.drawImage(img, Math.round(cx - dw * 0.5), topY, dw, dh);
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
  // 5. 全部 32 张青铜手绘像素精灵建筑库 + 动态实体精灵（严格 OCEAN_SAFE_SPRITES 守卫！）
  // =========================================================================
  const OCEAN_SAFE_SPRITES = new Set([
    'bld_b_ocean_house', 'bld_b_ocean_villa', 'bld_b_ocean_granary',
    'bld_b_ocean_foundry', 'bld_b_ocean_market', 'bld_b_ocean_wharf',
    'bld_b_ocean_library', 'bld_b_ocean_temple', 'bld_b_ocean_barracks',
    'bld_b_ocean_furnace',
    'bld_b_prop_ingots', 'bld_b_prop_crates',
    'bld_b_wonder_ocean_s1', 'bld_b_wonder_ocean_s2',
    'spr_bronze_sub_pod', 'spr_ocean_convoy', 'spr_raider_ocean',
    'spr_pest_urchin', 'spr_reef_fish', 'spr_jelly_glow'
  ]);

  const BLD_SPRITE_META = {
    bld_b_house:          { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.74 },
    bld_b_villa:          { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.52, doorOffY: 0.72 },
    bld_b_granary:        { footInsetRatio: 0.07, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.70 },
    bld_b_foundry:        { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.58, doorOffY: 0.68 },
    bld_b_kiln:           { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.30, doorOffY: 0.74 },
    bld_b_textile:        { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.72 },
    bld_b_market:         { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.68 },
    bld_b_bank:           { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.44, doorOffY: 0.72 },
    bld_b_wharf:          { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.68 },
    bld_b_library:        { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.72 },
    bld_b_theatre:        { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.56 },
    bld_b_temple:         { footInsetRatio: 0.08, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.44 },
    bld_b_barracks:       { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.76 },
    bld_b_wall:           { footInsetRatio: 0.04, shadowRxRatio: 0.34, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.34 },
    bld_b_mine:           { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.66 },
    bld_b_furnace:        { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.80 },
    bld_b_ocean_house:    { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.62, doorOffY: 0.72 },
    bld_b_ocean_villa:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.74 },
    bld_b_ocean_granary:  { footInsetRatio: 0.04, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.72 },
    bld_b_ocean_foundry:  { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.34, doorOffY: 0.72 },
    bld_b_ocean_market:   { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.64 },
    bld_b_ocean_wharf:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.66 },
    bld_b_ocean_library:  { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.62 },
    bld_b_ocean_temple:   { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.34 },
    bld_b_ocean_barracks: { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.58, doorOffY: 0.78 },
    bld_b_ocean_furnace:  { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.78 },
    bld_b_prop_ingots:    { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_b_prop_crates:    { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_b_wonder_land_s1: { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_land_s2: { footInsetRatio: 0.04, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_ocean_s1:{ footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_ocean_s2:{ footInsetRatio: 0.04, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 }
  };

  function drawBuildingSprite(ctx, key, footX, footY, scale = 1, opts = {}) {
    if (!key) return null;
    // 水下硬科幻纯净守卫：绝不允许任何干陆精灵在水下渲染！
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
      : Math.round(dh * (meta.footInsetRatio !== undefined ? meta.footInsetRatio : 0.05));

    const fx = Math.round(footX);
    const fy = Math.round(footY);
    const dx = Math.round(footX - dw * 0.5);
    const dy = Math.round(footY - dh + footInset);

    if (!opts.noShadow) {
      const shadowRx = opts.shadowRx !== undefined
        ? Math.round(opts.shadowRx)
        : Math.max(4, Math.round(dw * (meta.shadowRxRatio || 0.44)));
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
      drawBayerPixelLight(ctx, fx, Math.round(dy + dh * 0.52), Math.round(Math.max(dw, dh) * 0.62), hoverCol, 0.44);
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
      doorY: Math.round(dy + dh * (meta.doorOffY !== undefined ? meta.doorOffY : 0.72))
    };
  }

  // 动态精灵渲染器（商船/货运艇、车队/深海商队、敌袭、害虫、飞鸟/游鱼/水母）
  function drawEntitySprite(ctx, key, cx, cy, w, h, opts = {}) {
    if (!key) return null;
    if (opts.isOcean && !OCEAN_SAFE_SPRITES.has(key)) return null;
    const img = getImageByKey(key);
    if (!isImgReady(img)) return null;

    if (activeEntitySpriteTracker && opts.track !== false) {
      activeEntitySpriteTracker.add(key);
    }

    const dw = Math.max(4, Math.round(w));
    const dh = Math.max(4, Math.round(h));
    const ix = Math.round(cx);
    const iy = Math.round(cy);

    if (opts.shadowRx && opts.shadowRy) {
      drawPixelOvalShadow(ctx, ix, iy + Math.round(opts.shadowYOff || dh * 0.42), Math.round(opts.shadowRx), Math.round(opts.shadowRy));
    }

    if (opts.isHovered) {
      const hoverCol = opts.isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(250, 204, 21, 0.58)';
      drawBayerPixelLight(ctx, ix, iy, Math.round(Math.max(dw, dh) * 0.65), hoverCol, 0.48);
    }

    drawCrispSpritePx(
      ctx, img, ix, iy, dw, dh,
      !!opts.flipX,
      opts.alpha !== undefined ? opts.alpha : 1,
      opts.scaleX || 1,
      opts.scaleY || 1
    );

    if (opts.isHovered) {
      ctx.save();
      ctx.strokeStyle = opts.isOcean ? '#5eead4' : '#facc15';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeRect(Math.round(ix - dw * 0.5) - 0.5, Math.round(iy - dh * 0.5) - 0.5, dw + 1, dh + 1);
      ctx.restore();
    }

    return { key, x: Math.round(ix - dw * 0.5), y: Math.round(iy - dh * 0.5), w: dw, h: dh };
  }

  // 活态城邦旗帜（陆地：赤陶青铜流苏旗；水下：发光藻碧洋流导标飘带）
  function drawFlutteringBanner(ctx, x, y, t, isOcean, scale = 1, seed = 0) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const poleH = Math.max(5, Math.round(10 * scale));
    const bd = isOcean ? '#0a161d' : '#261e15';
    const poleCol = isOcean ? '#14b8a6' : '#b45309';
    const flagMain = isOcean ? '#0f766e' : '#c2410c';
    const flagHi = isOcean ? '#5eead4' : '#f59e0b';
    const flagTip = isOcean ? '#ccfbf1' : '#fef08a';

    // 旗杆
    px(ctx, ix - 1, iy - poleH, bd, 3, poleH + 1);
    px(ctx, ix, iy - poleH + 1, poleCol, 1, poleH - 1);
    px(ctx, ix, iy - poleH, flagTip, 1, 1);

    // 三段随风/随流波浪飘动旗面
    const segs = scale >= 0.7 ? 3 : 2;
    const segW = Math.max(2, Math.round(2.4 * scale));
    const segH = Math.max(2, Math.round(3.4 * scale));
    for (let s = 0; s < segs; s++) {
      const wave = Math.round(Math.sin(t * (isOcean ? 3.2 : 5.4) + seed - s * 1.1) * (0.7 + s * 0.45));
      const fx = ix + 1 + s * segW;
      const fy = iy - poleH + 1 + wave;
      const col = s === segs - 1 ? flagTip : (s === 1 ? flagHi : flagMain);
      px(ctx, fx, fy - 1, bd, segW + 1, segH + 2);
      px(ctx, fx, fy, col, segW, Math.max(1, segH - (s === segs - 1 ? 1 : 0)));
    }
  }

  function drawBronzeHouseSprite(ctx, x, y, isVilla, isOcean, cozyGlow, scale = 1) {
    const key = isOcean
      ? (isVilla ? 'bld_b_ocean_villa' : 'bld_b_ocean_house')
      : (isVilla ? 'bld_b_villa' : 'bld_b_house');
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    if (box && cozyGlow > 0.15) {
      const r = Math.max(7, Math.round((isVilla ? 17 : 13) * scale));
      const col = isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(251, 191, 36, 0.62)';
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, col, 0.24 + cozyGlow * 0.34);
      if (scale >= 0.55) {
        // 暖炉灯窗 / 生物微光窗格（随寒冬围炉权重柔和点亮）
        const winCol = isOcean ? '#99f6e4' : '#fde047';
        const winCore = isOcean ? '#f0fdfa' : '#fef9c3';
        const wx1 = box.x + Math.round(box.w * (isVilla ? 0.28 : 0.34));
        const wy1 = box.y + Math.round(box.h * 0.54);
        px(ctx, wx1, wy1, winCol, 2, 2);
        if (cozyGlow > 0.55) px(ctx, wx1, wy1, winCore, 1, 1);
        if (isVilla) {
          const wx2 = box.x + Math.round(box.w * 0.68);
          px(ctx, wx2, wy1, winCol, 2, 2);
          if (cozyGlow > 0.55) px(ctx, wx2, wy1, winCore, 1, 1);
        }
        px(ctx, box.doorX - 1, box.doorY - 1, winCol, 2, 2);
      }
    }
    return box;
  }

  function drawBronzeBankSprite(ctx, x, y, t, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_villa' : 'bld_b_bank';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale),
        isOcean ? 'rgba(94, 234, 212, 0.78)' : 'rgba(253, 224, 71, 0.78)', 0.66);
    } else if (cozyGlow > 0.15 || isOcean) {
      const str = Math.max(isOcean ? 0.32 : 0, 0.20 + cozyGlow * 0.34);
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 6) * scale),
        isOcean ? 'rgba(253, 230, 138, 0.48)' : 'rgba(251, 191, 36, 0.58)', str);
    }
    if (isOcean && scale >= 0.7) {
      const gl = Math.sin(t * 4.2) > 0.2 ? '#fef9c3' : '#5eead4';
      px(ctx, box.footX - 1, box.y + Math.round(box.h * 0.30), gl, 2, 2);
    }
    return box;
  }

  function drawBronzeMarketSprite(ctx, x, y, t, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_market' : 'bld_b_market';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    // 集市飘扬商旗 / 深海暖流导标
    if (scale >= 0.4) {
      drawFlutteringBanner(ctx, box.x + Math.round(box.w * 0.78), box.y + Math.round(box.h * 0.28), t, isOcean, scale * 0.92, 0.7);
    }
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.52), Math.round(24 * scale),
        isOcean ? 'rgba(94, 234, 212, 0.76)' : 'rgba(254, 240, 138, 0.76)', 0.64);
    } else if (cozyGlow > 0.15) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 6) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(251, 191, 36, 0.58)', 0.20 + cozyGlow * 0.32);
    }
    return box;
  }

  function drawBronzeLibrarySprite(ctx, x, y, t, isOcean, cozyGlow, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_library' : 'bld_b_library';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    if (cozyGlow > 0.15 || isOcean) {
      const str = Math.max(isOcean ? 0.34 : 0, 0.20 + cozyGlow * 0.32);
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 6) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.56)' : 'rgba(251, 191, 36, 0.54)', str);
    }
    return box;
  }

  function drawBronzeTempleSprite(ctx, x, y, t, isOcean, cozyGlow, isFestival, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_temple' : 'bld_b_temple';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const pulse = Math.sin(t * 3.4) * 0.5 + 0.5;
    if (isFestival || cozyGlow > 0.15 || isOcean) {
      const r = Math.round(((isFestival ? 26 : (14 + cozyGlow * 8)) + pulse * 3) * scale);
      const col = isFestival
        ? (isOcean ? 'rgba(94, 234, 212, 0.68)' : 'rgba(253, 224, 71, 0.68)')
        : (isOcean ? 'rgba(94, 234, 212, 0.54)' : 'rgba(251, 191, 36, 0.54)');
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, col, isFestival ? 0.58 : Math.max(isOcean ? 0.36 : 0, 0.22 + cozyGlow * 0.30));
    }
    return box;
  }

  function drawBronzeTheatreSprite(ctx, x, y, t, isOcean, cozyGlow, isFestival, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_temple' : 'bld_b_theatre';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    if (isFestival || flash > 0) {
      const r = Math.round(24 * scale);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.46), r,
        isOcean ? 'rgba(94, 234, 212, 0.68)' : 'rgba(253, 224, 71, 0.68)', 0.58);
      if (scale >= 0.7) {
        for (let k = 0; k < 3; k++) {
          const ph = (t * 0.8 + k / 3) % 1;
          const nx = box.footX + Math.round(Math.sin(t * 3 + k * 2.1) * 10);
          const ny = box.y + Math.round(box.h * 0.35 - ph * 18);
          px(ctx, nx, ny, isOcean ? '#5eead4' : '#fde047', 2, 2);
        }
      }
    } else if (cozyGlow > 0.15) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 5) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(251, 191, 36, 0.50)', 0.20 + cozyGlow * 0.28);
    }
    return box;
  }

  function drawBronzeFoundrySprite(ctx, x, y, t, isOcean, cozyGlow, boosted, flare, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_foundry' : 'bld_b_foundry';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const pulse = Math.sin(t * 8.5) * 0.5 + 0.5;
    const boostM = (boosted ? 1.28 : 1.0) + Math.min(0.4, flare * 0.5);
    const glowR = Math.round((18 + cozyGlow * 8) * scale * boostM);

    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR, 'rgba(45, 212, 191, 0.68)', 0.48 + cozyGlow * 0.16);
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round(glowR * 0.55), 'rgba(253, 224, 71, 0.52)', 0.44);
      // 热泉气泡柱（水下严禁烟雾！）
      const ventX = box.footX;
      const ventY = box.y + Math.round(box.h * 0.12);
      const cnt = scale >= 0.7 ? 6 : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * (boosted ? 1.55 : 1.05) + k / cnt) % 1;
        const bx = ventX + Math.round(Math.sin(t * 3.1 + k * 2.0) * (2.6 + ph * 2.4) * scale);
        const by = ventY - Math.round(ph * 20 * scale);
        const bsz = (k % 2 === 0 && scale >= 0.75) ? 2 : 1;
        px(ctx, bx, by, k % 2 === 0 ? '#e0f2fe' : '#99f6e4', bsz, bsz);
      }
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR, 'rgba(249, 115, 22, 0.74)', 0.52 + cozyGlow * 0.18);
      if (scale >= 0.65) {
        px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.4 ? '#fef08a' : '#fb923c', 2, 2);
      }
      // 熔炉缕缕青白炊烟与锻火星点
      const chimX = box.x + Math.round(box.w * 0.50);
      const chimY = box.y + Math.round(box.h * 0.08);
      const puffs = scale >= 0.7 ? 5 : 3;
      for (let k = 0; k < puffs; k++) {
        const ph = (t * (boosted ? 0.98 : 0.68) + k / puffs) % 1;
        const sx = chimX + Math.round((ph * 5 + Math.sin(t * 2.2 + k * 1.9) * (2.2 + ph * 3.2)) * scale);
        const sy = chimY - Math.round((2 + ph * 21) * scale);
        const sz = ph > 0.52 ? Math.max(2, Math.round(3.5 * scale)) : Math.max(1, Math.round(2 * scale));
        const alphaCol = ph > 0.72 ? 'rgba(226,232,240,0.34)' : (ph > 0.38 ? 'rgba(226,232,240,0.58)' : 'rgba(203,213,225,0.74)');
        px(ctx, sx, sy, alphaCol, sz, Math.max(1, sz - 1));
      }
      if (scale >= 0.65 && (boosted || pulse > 0.6)) {
        const ex = chimX + Math.round(Math.cos(t * 7.2) * 4.5);
        const ey = chimY - Math.round(((t * 19) % 15));
        px(ctx, ex, ey, '#fef08a', 1, 1);
      }
    }
    return box;
  }

  function drawBronzeKilnSprite(ctx, x, y, t, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_foundry' : 'bld_b_kiln';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered, flipX: isOcean });
    if (!box) return null;
    const glowR = Math.round((flash > 0 ? 24 : (15 + cozyGlow * 7)) * scale);
    if (isOcean) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.65), glowR, 'rgba(94, 234, 212, 0.62)', flash > 0 ? 0.66 : (0.44 + cozyGlow * 0.14));
      const ventY = box.y + Math.round(box.h * 0.14);
      const cnt = scale >= 0.7 ? 5 : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * 0.95 + k / cnt) % 1;
        px(ctx, box.footX + Math.round(Math.sin(t * 2.6 + k * 2) * 2.8 * scale), ventY - Math.round(ph * 17 * scale), k % 2 === 0 ? '#ccfbf1' : '#5eead4', 1, 1);
      }
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR, 'rgba(249, 115, 22, 0.70)', flash > 0 ? 0.66 : (0.48 + cozyGlow * 0.16));
      const chimX = box.x + Math.round(box.w * 0.54);
      const chimY = box.y + Math.round(box.h * 0.09);
      const puffs = scale >= 0.7 ? 4 : 2;
      for (let k = 0; k < puffs; k++) {
        const ph = (t * 0.64 + k / puffs) % 1;
        const sx = chimX + Math.round((ph * 4 + Math.sin(t * 2 + k * 2) * 2.6) * scale);
        const sy = chimY - Math.round((1 + ph * 18) * scale);
        px(ctx, sx, sy, ph > 0.68 ? 'rgba(226,232,240,0.34)' : 'rgba(226,232,240,0.62)', Math.max(2, Math.round(2.5 * scale)), 2);
      }
    }
    return box;
  }

  function drawBronzeFurnaceSprite(ctx, x, y, t, isOcean, cozyGlow, boosted, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_furnace' : 'bld_b_furnace';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const pulse = Math.sin(t * 10.5) * 0.5 + 0.5;
    const r = Math.round(((boosted ? 28 : 22) + cozyGlow * 5 + pulse * 4) * scale);
    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, 'rgba(45, 212, 191, 0.72)', 0.56 + cozyGlow * 0.12);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.30), Math.round(r * 0.75), 'rgba(253, 224, 71, 0.54)', 0.46);
      const cnt = scale >= 0.7 ? 7 : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * 1.45 + k / cnt) % 1;
        px(ctx, box.footX + Math.round(Math.sin(t * 3.8 + k * 1.7) * 4 * scale), box.y - Math.round(ph * 22 * scale), k % 2 === 0 ? '#fef9c3' : '#5eead4', 2, 1);
      }
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, 'rgba(251, 146, 60, 0.78)', 0.60 + cozyGlow * 0.14);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.14), Math.round(r * 0.65), 'rgba(254, 240, 138, 0.60)', 0.52);
      if (scale >= 0.65) {
        px(ctx, box.doorX - 1, box.doorY - 1, '#ffffff', 2, 2);
      }
      // 高温炉顶炽热火星 + 袅袅热烟
      const cnt = scale >= 0.7 ? 6 : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * 1.15 + k / cnt) % 1;
        const sx = box.footX + Math.round((ph * 4 + Math.sin(t * 4.5 + k * 2.1) * 4.2) * scale);
        const sy = box.y + Math.round(box.h * 0.08 - ph * 22 * scale);
        if (k % 3 === 0) {
          px(ctx, sx, sy, 'rgba(226, 232, 240, 0.52)', 2, 2);
        } else {
          px(ctx, sx, sy, k % 2 === 0 ? '#fef08a' : '#f97316', 1, 1);
        }
      }
    }
    return box;
  }

  function drawBronzeTextileSprite(ctx, x, y, t, isOcean, cozyGlow, scale = 1) {
    const key = isOcean ? 'bld_b_ocean_market' : 'bld_b_textile';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    if (!box) return null;
    if (cozyGlow > 0.15 || isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 4) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.50)' : 'rgba(251, 191, 36, 0.48)', Math.max(isOcean ? 0.34 : 0, 0.18 + cozyGlow * 0.28));
    }
    return box;
  }

  function drawBronzeGranarySprite(ctx, x, y, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_granary' : 'bld_b_granary';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale),
        isOcean ? 'rgba(153, 246, 228, 0.74)' : 'rgba(254, 240, 138, 0.74)', 0.62);
    } else if (cozyGlow > 0.15) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + cozyGlow * 5) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(251, 191, 36, 0.48)', 0.18 + cozyGlow * 0.28);
    }
    return box;
  }

  function drawBronzeWharfSprite(ctx, x, y, t, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_wharf' : 'bld_b_wharf';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;

    // 活态码头吊臂动画（轻柔摆动起吊货箱 / 深海液力吊臂起吊珠贝舱）
    if (scale >= 0.42) {
      const sway = Math.sin(t * 1.45) * (scale >= 0.7 ? 2.4 : 1.2);
      const lift = Math.sin(t * 1.45 + 0.8) * (scale >= 0.7 ? 2.2 : 1.0);
      const baseX = box.x + Math.round(box.w * 0.76);
      const baseY = box.y + Math.round(box.h * 0.46);
      const mastH = Math.max(5, Math.round(13 * scale));
      const tipX = Math.round(baseX + (scale >= 0.7 ? 11 : 6) + sway);
      const tipY = Math.round(baseY - mastH - 2 + Math.abs(sway) * 0.35);
      const bd = isOcean ? '#0a161d' : '#261e15';
      const armCol = isOcean ? '#2dd4bf' : '#b45309';

      // 垂直吊杆
      px(ctx, baseX - 1, baseY - mastH, bd, 3, mastH + 1);
      px(ctx, baseX, baseY - mastH + 1, armCol, 1, mastH - 1);

      // 倾斜吊臂像素连线
      const steps = Math.max(5, Math.round(12 * scale));
      for (let i = 0; i <= steps; i++) {
        const u = i / steps;
        const ax = Math.round(baseX + (tipX - baseX) * u);
        const ay = Math.round((baseY - mastH + 2) + (tipY - (baseY - mastH + 2)) * u);
        px(ctx, ax, ay - 1, bd, 2, 3);
        px(ctx, ax, ay, i === steps ? (isOcean ? '#ccfbf1' : '#fef08a') : armCol, 1, 1);
      }

      // 垂挂缆绳与摇曳货箱/浮舱
      const ropeLen = Math.max(3, Math.round((7 + lift) * scale));
      const cargoX = tipX + Math.round(Math.sin(t * 2.2) * 0.7);
      const cargoY = tipY + ropeLen;
      px(ctx, tipX, tipY + 1, isOcean ? '#99f6e4' : '#e7e5e4', 1, ropeLen);
      const cw = Math.max(3, Math.round(5 * scale));
      const ch = Math.max(2, Math.round(4 * scale));
      drawOutlinedRect(ctx, cargoX - Math.floor(cw / 2), cargoY, cw, ch, isOcean ? '#0f766e' : '#d97706', bd);
      px(ctx, cargoX - Math.floor(cw / 2) + 1, cargoY + 1, isOcean ? '#5eead4' : '#fef08a', Math.max(1, cw - 2), 1);
    }

    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.52), Math.round(24 * scale),
        isOcean ? 'rgba(94, 234, 212, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.62);
    } else if (cozyGlow > 0.15 || isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 6) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.54)' : 'rgba(251, 191, 36, 0.54)', Math.max(isOcean ? 0.34 : 0, 0.20 + cozyGlow * 0.32));
    }
    return box;
  }

  function drawBronzeSpySprite(ctx, x, y, t, isOcean, cozyGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_house' : 'bld_b_house';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const sigPulse = Math.sin(t * 4.6) * 0.5 + 0.5;
    const lx = box.x + Math.round(box.w * 0.72);
    const ly = box.y + Math.round(box.h * 0.42);
    drawBayerPixelLight(ctx, lx, ly, Math.round((flash > 0 ? 22 : (11 + cozyGlow * 6)) * scale),
      'rgba(45, 212, 191, 0.64)', flash > 0 ? 0.66 : (0.34 + cozyGlow * 0.16 + sigPulse * 0.14));
    if (scale >= 0.65) {
      px(ctx, lx, ly, sigPulse > 0.4 ? '#ccfbf1' : '#2dd4bf', 2, 2);
    }
    return box;
  }

  function drawBronzeMineSprite(ctx, x, y, t, isOcean, cozyGlow, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_foundry' : 'bld_b_mine';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const pulse = Math.sin(t * 4.2) * 0.5 + 0.5;
    const rad = Math.round((14 + cozyGlow * 6) * scale);
    drawBayerPixelLight(ctx, box.doorX, box.doorY, rad,
      isOcean ? 'rgba(94, 234, 212, 0.60)' : 'rgba(251, 191, 36, 0.58)', 0.36 + cozyGlow * 0.18);
    if (scale >= 0.65 && pulse > 0.4) {
      px(ctx, box.doorX, box.doorY - 1, isOcean ? '#ccfbf1' : '#fef08a', 2, 2);
    }
    return box;
  }

  function drawBronzeBarracksSprite(ctx, x, y, t, isOcean, cozyGlow, boosted, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_barracks' : 'bld_b_barracks';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    // 兵营猎猎军旗
    if (scale >= 0.4) {
      drawFlutteringBanner(ctx, box.x + Math.round(box.w * 0.22), box.y + Math.round(box.h * 0.26), t, isOcean, scale * 0.96, 1.9);
    }
    if (flash > 0 || boosted) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale),
        isOcean ? 'rgba(94, 234, 212, 0.68)' : 'rgba(251, 113, 133, 0.62)', flash > 0 ? 0.65 : 0.42);
    } else if (cozyGlow > 0.15) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + cozyGlow * 5) * scale),
        isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(251, 191, 36, 0.52)', 0.20 + cozyGlow * 0.28);
    }
    return box;
  }

  function drawBronzeWallSprite(ctx, x, y, t, isOcean, cozyGlow, hasRaid, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_b_ocean_barracks' : 'bld_b_wall';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    // 城墙/礁壁岗楼旗帜
    if (scale >= 0.4) {
      drawFlutteringBanner(ctx, box.x + Math.round(box.w * 0.74), box.y + Math.round(box.h * 0.24), t, isOcean, scale * 0.90, 3.1);
    }
    const beaconY = box.y + Math.round(box.h * (isOcean ? 0.24 : 0.32));
    if (hasRaid || flash > 0 || cozyGlow > 0.15 || isOcean) {
      const pulse = Math.sin(t * (hasRaid ? 9.0 : 3.5)) * 0.5 + 0.5;
      const rad = Math.round(((hasRaid ? 26 : (flash > 0 ? 22 : (12 + cozyGlow * 7))) + pulse * 3) * scale);
      const col = hasRaid
        ? 'rgba(251, 113, 133, 0.68)'
        : (isOcean ? 'rgba(94, 234, 212, 0.62)' : 'rgba(251, 191, 36, 0.60)');
      drawBayerPixelLight(ctx, box.footX, beaconY, rad, col, hasRaid ? 0.62 : Math.max(isOcean ? 0.36 : 0, 0.20 + cozyGlow * 0.30));
      if (scale >= 0.7 && (hasRaid || cozyGlow > 0.35 || pulse > 0.5)) {
        px(ctx, box.footX, beaconY, isOcean ? '#ffffff' : '#fef08a', 2, 2);
      }
    }
    return box;
  }

  // 四阶青铜奇观：青铜太阳阶梯塔 / 深海青铜潮汐神殿
  function drawBronzeWonder(ctx, x, y, ws, t, isOcean, cozyGlow, isOverview = false, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const pulseBoost = sceneSim.wonderPulse > 0 ? 1.35 : 1.0;

    // 阶段 0：蓝图奠基石环与青铜定标桩
    if (ws <= 0) {
      const sc = isOverview ? 0.52 : 1.0;
      const rx = Math.round(25 * sc);
      const ry = Math.round(9 * sc);
      const cy = iy - Math.round(5 * sc);
      drawPixelOvalShadow(ctx, ix, cy + Math.round(3 * sc), rx + 2, ry + 1);
      const stFill = isOcean ? '#243b46' : '#c4a97e';
      const stHi = isOcean ? '#5eead4' : '#fef3c7';
      const stBd = isOcean ? '#0a161d' : '#261e15';
      for (let i = 0; i < 12; i++) {
        const ang = (i / 12) * Math.PI * 2;
        const sx = Math.round(ix + Math.cos(ang) * rx);
        const sy = Math.round(cy + Math.sin(ang) * ry);
        const sw = Math.max(2, Math.round(4 * sc));
        const sh = Math.max(2, Math.round(3 * sc));
        drawOutlinedRect(ctx, sx - Math.floor(sw / 2), sy - Math.floor(sh / 2), sw, sh, stFill, stBd);
        px(ctx, sx - Math.floor(sw / 2), sy - Math.floor(sh / 2), stHi, Math.max(1, sw - 1), 1);
      }
      const stakes = [[-rx, 0], [rx, 0], [0, -ry], [0, ry]];
      const poleH = Math.max(4, Math.round(10 * sc));
      for (let i = 0; i < stakes.length; i++) {
        const pxX = ix + stakes[i][0];
        const pxY = cy + stakes[i][1];
        if (isOcean) {
          px(ctx, pxX - 1, pxY - poleH, '#0a161d', 3, poleH + 1);
          px(ctx, pxX, pxY - poleH + 1, '#0f766e', 1, poleH - 1);
          px(ctx, pxX, pxY - poleH, '#5eead4', 2, 2);
        } else {
          px(ctx, pxX - 1, pxY - poleH, '#261e15', 3, poleH + 1);
          px(ctx, pxX, pxY - poleH + 1, '#b45309', 1, poleH - 1);
          px(ctx, pxX + 1, pxY - poleH, i % 2 === 0 ? '#facc15' : '#0d9488', Math.max(2, Math.round(3 * sc)), 2);
        }
      }
      drawBayerPixelLight(ctx, ix, cy - Math.round(2 * sc), Math.round((isOverview ? 16 : 26) * pulseBoost),
        isOcean ? 'rgba(94, 234, 212, 0.44)' : 'rgba(254, 240, 138, 0.44)',
        (0.34 + Math.sin(t * 2.8) * 0.08) * pulseBoost);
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
      ? (isS2 ? 'bld_b_wonder_ocean_s2' : 'bld_b_wonder_ocean_s1')
      : (isS2 ? 'bld_b_wonder_land_s2' : 'bld_b_wonder_land_s1');

    let sc;
    if (isOverview) {
      sc = ws === 1 ? 0.46 : (ws === 2 ? 0.52 : (ws === 3 ? 0.54 : 0.58));
    } else {
      sc = ws === 1 ? 0.88 : (ws === 2 ? 0.98 : (ws === 3 ? 0.96 : 1.04));
    }

    // 4 阶宏伟落成光环（太阳金辉 / 热泉青金圣环，随寒冬围炉权重倍增璀璨）
    if (ws >= 4) {
      const auraY = iy - Math.round(isOverview ? 17 : 32);
      const outerR = Math.round((isOverview ? 26 : 46) * (0.94 + Math.sin(t * 2.4) * 0.06) * pulseBoost);
      drawBayerPixelLight(ctx, ix, auraY, outerR,
        isOcean ? 'rgba(45, 212, 191, 0.58)' : 'rgba(251, 191, 36, 0.58)',
        (0.46 + cozyGlow * 0.22) * pulseBoost);
    }

    const box = drawBuildingSprite(ctx, key, ix, iy, sc, { isOcean, isHovered });
    if (!box) return null;

    const midY = box.y + Math.round(box.h * 0.42);
    if (ws === 1) {
      if (Math.sin(t * 5.2) > 0.2) {
        const gx = box.x + Math.round(box.w * (0.34 + 0.32 * (Math.cos(t * 1.4) * 0.5 + 0.5)));
        const gy = box.y + Math.round(box.h * 0.52);
        px(ctx, gx, gy - 2, '#fef9c3', 1, 5);
        px(ctx, gx - 2, gy, '#fef9c3', 5, 1);
      }
    } else if (ws === 2) {
      const lineY = box.y + Math.round(box.h * 0.68);
      const span = Math.round(box.w * 0.28);
      px(ctx, ix - span, lineY, isOcean ? '#5eead4' : '#fde047', span * 2, 1);
      drawBayerPixelLight(ctx, ix, midY, Math.round(24 * sc * pulseBoost),
        isOcean ? 'rgba(94, 234, 212, 0.50)' : 'rgba(251, 191, 36, 0.48)',
        (0.36 + cozyGlow * 0.14 + Math.sin(t * 3.1) * 0.08) * pulseBoost);
    } else if (ws === 3) {
      const ringY = box.y + Math.round(box.h * 0.32);
      drawBayerPixelLight(ctx, ix, ringY, Math.round(26 * sc * pulseBoost),
        isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(249, 115, 22, 0.56)',
        (0.44 + cozyGlow * 0.16 + Math.sin(t * 4.0) * 0.10) * pulseBoost);
      for (let k = 0; k < 3; k++) {
        const ang = t * 2.4 + (k * Math.PI * 2) / 3;
        const sx = ix + Math.round(Math.cos(ang) * 11 * sc);
        const sy = ringY + Math.round(Math.sin(ang) * 5 * sc);
        px(ctx, sx, sy, k === 0 ? '#ffffff' : (isOcean ? '#5eead4' : '#fef08a'), 2, 2);
      }
    } else if (ws >= 4) {
      const coreY = box.y + Math.round(box.h * 0.24);
      const innerR = Math.round((isOverview ? 16 : 26) * (0.92 + Math.sin(t * 3.4) * 0.08) * pulseBoost);
      drawBayerPixelLight(ctx, ix, coreY, innerR,
        isOcean ? 'rgba(254, 249, 195, 0.66)' : 'rgba(254, 240, 138, 0.70)',
        (0.56 + cozyGlow * 0.16) * pulseBoost);
      const moteCount = isOverview ? 5 : 9;
      for (let k = 0; k < moteCount; k++) {
        const ph = (t * 0.46 + k / moteCount) % 1;
        const mx = ix + Math.round(Math.sin(t * 1.9 + k * 2.3) * (isOverview ? 14 : 25));
        const my = box.y + Math.round(box.h * 0.52) - Math.round(ph * (isOverview ? 26 : 42));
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

  // 王庭中枢动态喷泉（陆地）/ 热泉圣池（水栖）
  function drawAcropolisCenterpiece(ctx, x, y, t, isOcean, cozyGlow, hasPlaza) {
    const ix = Math.round(x), iy = Math.round(y);
    if (isOcean) {
      const pulse = Math.sin(t * 4.2) * 0.5 + 0.5;
      const glowR = Math.round((hasPlaza ? 30 : 18) + cozyGlow * (hasPlaza ? 18 : 12));
      drawBayerPixelLight(ctx, ix, iy - 4, glowR,
        cozyGlow > 0.4 ? 'rgba(45, 212, 191, 0.68)' : 'rgba(94, 234, 212, 0.48)',
        0.38 + cozyGlow * 0.26);
      if (hasPlaza) {
        drawBayerPixelLight(ctx, ix, iy - 4, Math.round(glowR * 0.5), 'rgba(253, 230, 138, 0.48)', 0.42);
      }
      px(ctx, ix - 4, iy - 5, pulse > 0.45 ? '#fef9c3' : '#5eead4', 8, 2);
      const bCnt = hasPlaza ? 8 : 4;
      for (let i = 0; i < bCnt; i++) {
        const ph = (t * 0.85 + i / bCnt) % 1;
        const bx = ix + Math.round(Math.sin(t * 2.6 + i * 2.1) * (2.5 + ph * 4.5));
        const by = iy - 6 - Math.round(ph * (hasPlaza ? 26 : 16));
        px(ctx, bx, by, i % 2 === 0 ? '#ccfbf1' : '#fef9c3', i % 3 === 0 ? 2 : 1, i % 3 === 0 ? 2 : 1);
      }
    } else if (hasPlaza) {
      // 城邦喷泉水花与晶莹波纹
      for (let k = 0; k < 4; k++) {
        const ph = (t * 1.4 + k * 0.25) % 1;
        const ang = (k / 4) * Math.PI * 2 + t * 0.8;
        const sx = ix + Math.round(Math.cos(ang) * (4 + ph * 10));
        const sy = iy - 4 - Math.round(Math.sin(ph * Math.PI) * 9) + Math.round(Math.sin(ang) * 4);
        px(ctx, sx, sy, ph < 0.5 ? '#e0f2fe' : '#bae6fd', 2, 1);
      }
      px(ctx, ix - 2, iy - 6, '#e0f2fe', 4, 2);
      if (cozyGlow > 0.18) {
        drawBayerPixelLight(ctx, ix, iy - 2, Math.round(24 + cozyGlow * 14), 'rgba(251, 191, 36, 0.48)', 0.22 + cozyGlow * 0.26);
      }
    }
  }

  // 河港动态青铜商船（spr_bronze_galley）/ 深海洋流货运商舟（spr_bronze_sub_pod）+ 动态波纹尾迹
  function drawMerchantShip(ctx, x, y, t, isOcean, cozyGlow, flipX, scale = 1, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y + Math.sin(t * 3.1 + x * 0.05) * 1.4);
    const dir = flipX ? -1 : 1;
    const key = isOcean ? 'spr_bronze_sub_pod' : 'spr_bronze_galley';
    const baseW = 34;
    const baseH = isOcean ? 22 : 24;
    const dw = Math.max(14, Math.round(baseW * scale));
    const dh = Math.max(10, Math.round(baseH * scale));

    // 动态水流波纹 / 深海气泡推进尾迹
    for (let k = 1; k <= 5; k++) {
      const ph = ((t * 1.8 + k * 0.22) % 1);
      const wx = ix - dir * Math.round((11 + k * 4.5 + ph * 3) * scale);
      const wy = iy + Math.round((4 + Math.sin(t * 5.2 + k * 1.3) * 1.3) * scale);
      if (isOcean) {
        const bCol = k % 2 === 0 ? 'rgba(153, 246, 228, 0.78)' : 'rgba(204, 251, 241, 0.64)';
        px(ctx, wx, wy - Math.round(ph * 4 * scale), bCol, k <= 2 ? 2 : 1, k <= 2 ? 2 : 1);
      } else {
        const rLen = Math.max(2, Math.round((5 - k * 0.6) * scale));
        px(ctx, wx - Math.floor(rLen / 2), wy, 'rgba(240, 249, 255, 0.80)', rLen, 1);
        if (k <= 3) {
          px(ctx, wx - Math.floor(rLen / 2), wy + Math.max(1, Math.round(2 * scale)), 'rgba(186, 230, 253, 0.56)', Math.max(1, rLen - 1), 1);
        }
      }
    }

    const drawn = drawEntitySprite(ctx, key, ix, iy - Math.round(2 * scale), dw, dh, {
      isOcean,
      flipX,
      isHovered,
      shadowRx: Math.round(dw * 0.40),
      shadowRy: Math.max(2, Math.round(dh * 0.18)),
      shadowYOff: Math.round(dh * 0.38)
    });

    if (!drawn) {
      // 图片尚未就绪时的极简安全占位
      drawPixelOval(ctx, ix, iy, Math.round(12 * scale), Math.round(4 * scale),
        isOcean ? '#0f766e' : '#92400e', isOcean ? '#5eead4' : '#f59e0b',
        isOcean ? '#134e4a' : '#5c2d0c', isOcean ? '#0a161d' : '#261e15');
    }

    // 船首航灯 / 深海导流灯（冬季围炉微光与水下常亮）
    const prowX = ix + dir * Math.round(dw * 0.42);
    if (isOcean) {
      drawBayerPixelLight(ctx, prowX, iy, Math.round((11 + cozyGlow * 6) * scale), 'rgba(94, 234, 212, 0.58)', 0.42 + cozyGlow * 0.16);
    } else if (cozyGlow > 0.18) {
      drawBayerPixelLight(ctx, prowX, iy - Math.round(2 * scale), Math.round((11 + cozyGlow * 6) * scale), 'rgba(251, 191, 36, 0.62)', 0.24 + cozyGlow * 0.34);
    }
  }

  // 活跃商路车队（spr_caravan_cart）/ 深海洋流护航商队（spr_ocean_convoy）
  function drawTradeCaravan(ctx, c, t, isOcean, scale = 1) {
    const key = isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart';
    const dw = Math.max(12, Math.round(28 * scale));
    const dh = Math.max(10, Math.round((isOcean ? 20 : 22) * scale));
    const bob = isOcean
      ? Math.sin(t * 3.0 + c.u * 12) * 1.1
      : -Math.abs(Math.sin(t * 9.5 + c.u * 18)) * 0.85;
    const cx = Math.round(c.x);
    const cy = Math.round(c.y + bob);

    const drawn = drawEntitySprite(ctx, key, cx, cy, dw, dh, {
      isOcean,
      flipX: c.flipX,
      shadowRx: Math.round(dw * 0.36),
      shadowRy: Math.max(2, Math.round(dh * 0.18)),
      shadowYOff: Math.round(dh * 0.38)
    });

    if (drawn && isOcean) {
      drawBayerPixelLight(ctx, cx, cy, Math.round(10 * scale), 'rgba(94, 234, 212, 0.44)', 0.34);
    }
  }

  // 季节性自然生灵（陆地：spr_bird_flock 飞鸟群；水下：spr_reef_fish 鱼群 + spr_jelly_glow 荧光水母）
  function drawAmbientWildlife(ctx, t, isOcean, sw, zoneId) {
    const list = sceneSim.wildlife;
    if (!list || !list.length) return;
    const isSub = zoneId !== 'overview';
    const sc = isSub ? 0.92 : 0.72;

    if (isOcean) {
      for (let i = 0; i < list.length; i++) {
        const w = list[i];
        if (w.kind === 'fish') {
          const wy = w.y + Math.sin(t * 2.8 + w.phase) * 2.2;
          drawEntitySprite(ctx, 'spr_reef_fish', w.x, wy, Math.round(18 * sc), Math.round(14 * sc), {
            isOcean: true,
            flipX: w.vx < 0,
            alpha: 0.90
          });
        } else if (w.kind === 'jelly') {
          const pulse = Math.sin(t * 2.6 + w.phase);
          const wy = w.y + pulse * 3.0;
          const sx = 1 - pulse * 0.08;
          const sy = 1 + pulse * 0.08;
          const glowStr = 0.28 + (sw ? sw.cozyGlow * 0.24 : 0);
          drawBayerPixelLight(ctx, w.x, wy, Math.round(13 * sc), 'rgba(94, 234, 212, 0.48)', glowStr);
          drawEntitySprite(ctx, 'spr_jelly_glow', w.x, wy, Math.round(16 * sc), Math.round(20 * sc), {
            isOcean: true,
            scaleX: sx,
            scaleY: sy,
            alpha: 0.86
          });
        }
      }
    } else {
      // 陆地飞鸟群：春夏最为活跃，秋季轻掠，寒冬稀疏高飞
      const summerBoost = sw ? (0.45 + sw.summer * 0.55 + sw.spring * 0.35 + sw.autumn * 0.25) : 0.8;
      for (let i = 0; i < list.length; i++) {
        const w = list[i];
        if (w.kind !== 'bird') continue;
        if (sw && sw.winter > 0.72 && i > 0) continue;
        const flap = Math.sin(t * 7.2 + w.phase);
        const wy = w.y + Math.sin(t * 2.1 + w.phase) * 2.5;
        // 地面微影增强高空纵深感
        drawPixelOvalShadow(ctx, w.x + 4, Math.min(WORLD_H - 12, wy + 24), Math.round(5 * sc), 2);
        drawEntitySprite(ctx, 'spr_bird_flock', w.x, wy, Math.round(20 * sc), Math.round(14 * sc), {
          isOcean: false,
          flipX: w.vx < 0,
          scaleY: 1 + flap * 0.12,
          alpha: Math.min(0.95, summerBoost)
        });
      }
    }
  }

  // 有机像素农田（与 stone_scene.js 同级精细，支持陆地青铜良田/真菌菌田/肉食晾架/水下潮汐藻庄）
  function drawFarmCropPlot(ctx, plot, plotSim, active, t, viewData) {
    if (!active) return;
    const profile = viewData.profile || {};
    const seasonId = (viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';
    const isOcean = !!profile.isAquatic;
    const isFungi = !!profile.isFungi;
    const isCarn = !!profile.isCarnivore;

    const g = plotSim.growth;
    const isRipe = g >= 0.85;
    const rows = 4;
    const cols = Math.max(4, Math.floor((plot.w - 8) / 8));

    if (isOcean) {
      const rowCount = 3;
      for (let r = 0; r < rowCount; r++) {
        const ry = Math.round(plot.y + 13 + r * ((plot.h - 22) / (rowCount - 1)));
        px(ctx, plot.x + 4, ry + 2, 'rgba(10, 34, 42, 0.50)', plot.w - 8, 2);
        for (let c = 0; c < cols; c++) {
          const cx = Math.round(plot.x + 8 + c * ((plot.w - 16) / Math.max(1, cols - 1)));
          const h = g < 0.35 ? 5 : (g < 0.85 ? 9 : 12);
          px(ctx, cx - 1, ry + 1, '#064e3b', 4, 2);
          for (let seg = 0; seg < h; seg += 2) {
            const u = seg / Math.max(1, h);
            const sw = Math.round(Math.sin(t * 2.7 + c * 0.9 + r * 1.4 - u * 2.4) * (2.2 * u));
            const sy = ry - seg;
            px(ctx, cx + sw - 1, sy - 1, '#042f2e', 4, 2);
            const col = u > 0.65 ? (isRipe ? '#5eead4' : '#2dd4bf') : (u > 0.3 ? '#0d9488' : '#0f766e');
            px(ctx, cx + sw, sy - 1, col, 2, 2);
            if (isRipe && seg === h - 2) px(ctx, cx + sw, sy - 1, '#a3e635', 1, 1);
          }
          if ((c + r) % 2 === 0) {
            const bx = cx + 3;
            drawOutlinedRect(ctx, bx - 2, ry, 5, 3, isRipe ? '#e2e8f0' : '#94a3b8', '#0a161d');
            px(ctx, bx - 1, ry, '#f8fafc', 3, 1);
            if (isRipe) px(ctx, bx, ry + 1, Math.sin(t * 5 + c + r) > 0 ? '#ffffff' : '#fef9c3', 2, 1);
          }
        }
      }
      const bubY = plot.y + plot.h - 8 - Math.round((t * 11 + plot.cx) % (plot.h - 14));
      px(ctx, plot.cx + Math.round(Math.sin(t * 2.3 + plot.cy) * 8), bubY, '#ccfbf1', 1, 1);
    } else if (isFungi) {
      for (let r = 0; r < 2; r++) {
        const ly = plot.y + 14 + r * Math.floor(plot.h - 28);
        drawOutlinedRect(ctx, plot.x + 5, ly, plot.w - 10, 7, '#451a03', '#1c1917');
        px(ctx, plot.x + 6, ly + 1, '#5c2d0c', plot.w - 12, 2);
        for (let c = 0; c < cols; c++) {
          const mx = Math.round(plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1)));
          const h = g < 0.35 ? 3 : (g < 0.8 ? 5 : 7);
          const capW = g < 0.35 ? 4 : (isRipe ? 7 : 5);
          px(ctx, mx, ly - h + 2, '#fef3c7', 2, h - 1);
          drawOutlinedRect(ctx, mx - Math.floor(capW / 2), ly - h - 1, capW, 3, isRipe ? '#f59e0b' : '#d97706', '#291509');
          if (isRipe) px(ctx, mx, ly - h, '#fef9c3', 1, 1);
        }
      }
    } else if (isCarn) {
      for (let r = 0; r < 2; r++) {
        const ry = r === 0 ? plot.y + 10 : plot.y + plot.h - 18;
        drawOutlinedRect(ctx, plot.x + 6, ry, plot.w - 12, 3, '#78350f', '#261e15');
        for (let c = 0; c < cols; c++) {
          const mx = plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1));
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
            px(ctx, cx + 1, ry - 1, '#86efac', 2, 1);
          } else if (g < 0.85) {
            const baseCol = isWinter ? '#3f6212' : '#14532d';
            const midCol = isWinter ? '#65a30d' : '#16a34a';
            const tipCol = isWinter ? '#bef264' : '#86efac';
            px(ctx, cx - 1, ry - 3, baseCol, 4, 5);
            px(ctx, cx + wind, ry - 6, baseCol, 2, 5);
            px(ctx, cx + wind, ry - 6, midCol, 2, 4);
            px(ctx, cx + wind - 1, ry - 6, tipCol, 2, 2);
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

  function drawFarmCanalEffects(ctx, L, t, hasAqueduct, boosted, isOcean) {
    const pts = L.canalPath;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1];
      for (let k = 0; k < 2; k++) {
        const u = ((t * (boosted ? 0.85 : 0.48) + i * 0.31 + k * 0.5) % 1);
        const wx = Math.round(a[0] + (b[0] - a[0]) * u);
        const wy = Math.round(a[1] + (b[1] - a[1]) * u);
        px(ctx, wx - 2, wy, boosted ? '#e0f2fe' : 'rgba(224,242,254,0.72)', 5, 1);
        if (boosted) px(ctx, wx, wy + 2, isOcean ? '#5eead4' : '#7dd3fc', 3, 1);
      }
    }
    if (!hasAqueduct) return;
    if (boosted || sceneSim.canalSplash > 0) {
      const gx = L.sluiceGate.x, gy = L.sluiceGate.y;
      drawBayerPixelLight(ctx, gx - 14, gy, 24, isOcean ? 'rgba(94, 234, 212, 0.62)' : 'rgba(56, 189, 248, 0.58)', 0.5);
      for (let k = 0; k < 4; k++) {
        const shift = Math.round((t * 22 + k * 14) % 42);
        px(ctx, gx - 26 - shift, 100, isOcean ? '#99f6e4' : '#bae6fd', 4, 1);
        px(ctx, gx - 26 - shift, 130, isOcean ? '#99f6e4' : '#bae6fd', 4, 1);
      }
    }
    if (isOcean) drawBayerPixelLight(ctx, L.sluiceGate.x, L.sluiceGate.y, 18, 'rgba(94,234,212,0.46)', 0.40);
  }

  // =========================================================================
  // 6. 23 物种真实精灵小人动画系统（9 大青铜时代岗位工具、货捆与交互）
  // =========================================================================
  function getJobDisplayName(jobId, profile) {
    if (profile && profile.jobNames && profile.jobNames[jobId]) return profile.jobNames[jobId];
    if (DATA && DATA.JOB_BY_ID && DATA.JOB_BY_ID[jobId]) return DATA.JOB_BY_ID[jobId].defaultName;
    return '城邦民';
  }

  function drawVillagerBundle(ctx, x, y, kind, isOcean = false) {
    const ix = Math.round(x), iy = Math.round(y);
    if (kind === 'grain') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#0f766e' : '#eab308', isOcean ? '#0a161d' : '#261e15');
      px(ctx, ix - 1, iy - 1, isOcean ? '#fef9c3' : '#fef08a', 3, 2);
    } else if (kind === 'bronze') {
      drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#d97706', '#261e15');
      px(ctx, ix - 2, iy - 1, '#fef08a', 4, 1);
    } else if (kind === 'ore') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#0d9488', '#0a161d');
      px(ctx, ix - 1, iy - 1, '#5eead4', 2, 2);
      px(ctx, ix + 1, iy - 1, '#e2e8f0', 1, 1);
    } else if (kind === 'cargo') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#1e3a46' : '#b45309', isOcean ? '#0a161d' : '#261e15');
      px(ctx, ix - 1, iy - 1, isOcean ? '#5eead4' : '#fde68a', 3, 2);
    } else if (kind === 'brick') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#334155' : '#c2410c', isOcean ? '#0a161d' : '#261e15');
      px(ctx, ix - 1, iy - 1, isOcean ? '#94a3b8' : '#fdba74', 3, 1);
    }
  }

  function drawVillagerTool(ctx, x, y, job, workPhase, flipX, isOcean) {
    const dir = flipX ? -1 : 1;
    const swing = Math.sin(workPhase);
    const ix = Math.round(x + dir * 10);
    const iy = Math.round(y - 2);
    const bd = isOcean ? '#0a161d' : '#261e15';
    const arcCol = isOcean ? '#99f6e4' : '#fef9c3';

    if (job === 'smelter') {
      // 青铜坩埚钳与赤金铜液闪光
      const sy = Math.round(swing * 4);
      px(ctx, ix - 1, iy - 5 + sy, bd, 3, 9);
      px(ctx, ix, iy - 4 + sy, '#d97706', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 6 + sy, 5, 3, isOcean ? '#5eead4' : '#f97316', bd);
      px(ctx, ix + (dir > 0 ? 1 : -3), iy - 5 + sy, '#fef08a', 3, 1);
      if (swing > 0.65) {
        px(ctx, ix + dir * 3, iy - 7 + sy, arcCol, 2, 1);
        px(ctx, ix + dir * 4, iy - 5 + sy, arcCol, 1, 2);
      }
    } else if (job === 'artisan') {
      // 砖模锤/织梭 + 挥锤弧光
      const sy = Math.round(swing * 5);
      px(ctx, ix - 1, iy - 6 + sy, bd, 3, 9);
      px(ctx, ix, iy - 5 + sy, isOcean ? '#cbd5e1' : '#92400e', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 7 + sy, 5, 3, '#f59e0b', bd);
      if (swing > 0.65) {
        px(ctx, ix + dir * 3, iy - 8 + sy, arcCol, 2, 1);
        px(ctx, ix + dir * 4, iy - 6 + sy, arcCol, 1, 3);
      }
    } else if (job === 'miner') {
      // 青铜鹤嘴镐 / 深海青铜矿楔 + 挥镐运动弧
      const sy = Math.round(swing * 6);
      px(ctx, ix - 1, iy - 7 + sy, bd, 3, 10);
      px(ctx, ix, iy - 6 + sy, isOcean ? '#cbd5e1' : '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#d97706', bd);
      px(ctx, ix - 2, iy - 8 + sy, '#fef08a', 5, 1);
      if (swing > 0.65) {
        px(ctx, ix + dir * 3, iy - 10 + sy, arcCol, 2, 1);
        px(ctx, ix + dir * 4, iy - 8 + sy, arcCol, 1, 3);
      }
    } else if (job === 'farmer') {
      // 青铜镰锄 / 深海铜刃藻耙 + 挥刃弧光
      const sy = Math.round(swing * 4);
      px(ctx, ix - 1, iy - 5 + sy, bd, 2, 10);
      px(ctx, ix, iy - 4 + sy, isOcean ? '#5eead4' : '#92400e', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy + 3 + sy, 4, 2, '#f59e0b', bd);
      if (swing > 0.65) {
        px(ctx, ix + dir * 3, iy + 1 + sy, arcCol, 1, 2);
        px(ctx, ix + dir * 2, iy + 3 + sy, arcCol, 2, 1);
      }
    } else if (job === 'lumberjack') {
      // 青铜伐斧 / 铜刃割藻刀 + 劈砍弧光
      const sy = Math.round(swing * 5);
      px(ctx, ix - 1, iy - 6 + sy, bd, 3, 9);
      px(ctx, ix, iy - 5 + sy, isOcean ? '#cbd5e1' : '#78350f', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 4, '#d97706', bd);
      px(ctx, ix + (dir > 0 ? 2 : -4), iy - 6 + sy, '#fef08a', 2, 2);
      if (swing > 0.65) {
        px(ctx, ix + dir * 4, iy - 8 + sy, arcCol, 1, 3);
        px(ctx, ix + dir * 3, iy - 5 + sy, arcCol, 2, 1);
      }
    } else if (job === 'soldier') {
      // 青铜长矛 + 圆盾 / 深海青铜长戟
      const thrust = Math.round(Math.max(0, swing) * 4);
      const sx = ix + dir * thrust;
      px(ctx, sx - 1, iy - 13, bd, 3, 18);
      px(ctx, sx, iy - 12, isOcean ? '#99f6e4' : '#78350f', 1, 16);
      drawOutlinedRect(ctx, sx - 1, iy - 16, 3, 4, '#f59e0b', bd);
      px(ctx, sx, iy - 15, '#fef08a', 1, 2);
      if (swing > 0.65) {
        px(ctx, sx + dir * 2, iy - 16, arcCol, 2, 1);
      }
      // 护盾
      drawOutlinedRect(ctx, ix - dir * 5, iy - 4, 4, 6, isOcean ? '#0f766e' : '#d97706', bd);
      px(ctx, ix - dir * 5 + 1, iy - 3, isOcean ? '#5eead4' : '#fef08a', 2, 2);
    } else if (job === 'scribe') {
      // 泥板/铭典刻板
      drawOutlinedRect(ctx, ix - 2, iy - 4, 5, 6, isOcean ? '#1e3a46' : '#e7e5e4', bd);
      px(ctx, ix - 1, iy - 3, isOcean ? '#5eead4' : '#78350f', 3, 1);
      px(ctx, ix - 1, iy - 1, isOcean ? '#5eead4' : '#78350f', 3, 1);
    } else if (job === 'banker') {
      // 青铜天平/金币账匣
      drawOutlinedRect(ctx, ix - 2, iy - 3, 5, 4, '#f59e0b', bd);
      px(ctx, ix - 1, iy - 2, '#fef08a', 3, 2);
    } else if (job === 'entertainer') {
      // 竖琴/声波共鸣叉
      const bob = Math.round(swing * 2);
      drawOutlinedRect(ctx, ix - 2, iy - 5 + bob, 4, 6, isOcean ? '#2dd4bf' : '#eab308', bd);
      px(ctx, ix - 1, iy - 4 + bob, '#ffffff', 2, 4);
    }
  }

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
    const cozyGlow = typeof opts.cozyGlow === 'number' ? opts.cozyGlow : 0;
    const jumpDy = v.jumpTimer > 0 ? -Math.sin((v.jumpTimer / 0.45) * Math.PI) * (isSub ? 9 : 5) : 0;

    let drawX = v.x;
    let drawY = v.y + jumpDy;
    let shadowY = v.y + Math.round(size * 0.42);
    let scaleX = 1;
    let scaleY = 1;

    if (loco === 'fly') {
      const hover = (isSub ? 7.2 : 5.2) + Math.sin(t * 3.8 + v.seed) * 1.8;
      drawX += Math.cos(t * 2.2 + v.seed) * (isSub ? 0.9 : 0.5);
      drawY -= hover;
      shadowY = v.y + Math.round(size * 0.42) + 2;
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.28), isSub ? 3 : 2);
    } else if (loco === 'swim') {
      const glideY = Math.sin(t * 2.8 + v.seed) * 1.35;
      drawX += Math.sin(t * 1.6 + v.seed) * (isSub ? 0.7 : 0.4);
      drawY += glideY;
      drawPixelOvalShadow(ctx, drawX, shadowY + 2, Math.round(size * 0.30), isSub ? 3 : 2);
    } else if (loco === 'sessile') {
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.34), isSub ? 3 : 2);
      if (opts.tendrilTarget) {
        drawSessileTendril(ctx, drawX, shadowY, opts.tendrilTarget[0], opts.tendrilTarget[1], t, v.seed, profile);
      }
    } else {
      const stepWave = Math.pow(Math.abs(Math.sin(v.phase)), 0.78);
      const hop = isMoving
        ? -stepWave * (isSub ? 2.4 : 1.6)
        : Math.sin(t * 2.3 + v.seed) * (isSub ? 0.55 : 0.35);
      drawY += hop;
      // 2.5D 挤压拉伸（行走轻弹 + 静止呼吸）
      if (isMoving) {
        const stretch = (stepWave - 0.45) * (isSub ? 0.14 : 0.12);
        scaleX = 1 - stretch;
        scaleY = 1 + stretch;
      } else {
        const breath = Math.sin(t * 2.4 + v.seed) * 0.03;
        scaleX = 1 - breath;
        scaleY = 1 + breath;
      }
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.30), isSub ? 3 : 2);
    }

    if (opts.isHovered) {
      ctx.strokeStyle = isOcean ? '#5eead4' : '#facc15';
      ctx.lineWidth = 1;
      ctx.strokeRect(Math.round(drawX - size * 0.5) - 0.5, Math.round(drawY - size * 0.5) - 0.5, Math.round(size) + 1, Math.round(size) + 1);
    }

    if (spImg) {
      if (loco === 'swim') {
        drawSwimmingSpritePx(ctx, spImg, drawX, drawY, size, size, t + v.seed, 5.2, isSub ? 1.3 : 0.9, v.flipX);
      } else if (loco === 'sessile') {
        drawSwayingSpritePx(ctx, spImg, drawX, drawY, size, size, t, v.seed, v.flipX);
      } else {
        drawCrispSpritePx(ctx, spImg, drawX, drawY, size, size, v.flipX, 1, scaleX, scaleY);
      }
    } else {
      const r = Math.max(3, Math.round(size * 0.25));
      drawOutlinedRect(ctx, drawX - r, drawY - r, r * 2, r * 2 + 2, '#0f766e', '#261e15');
    }

    if (v.carry) {
      const bx = drawX + (v.flipX ? -Math.round(size * 0.36) : Math.round(size * 0.36));
      const by = drawY + Math.round(size * 0.08);
      drawVillagerBundle(ctx, bx, by, v.carry, isOcean);
    }

    if (isSub && opts.showTool) {
      drawVillagerTool(ctx, drawX, drawY, v.job, v.workPhase, v.flipX, isOcean);
    } else if (isOcean && cozyGlow > 0.35) {
      const ox = Math.round(drawX + (v.flipX ? -Math.round(size * 0.38) : Math.round(size * 0.38)));
      const oy = Math.round(drawY - 2);
      px(ctx, ox - 1, oy - 1, '#0a161d', 4, 4);
      px(ctx, ox, oy, '#99f6e4', 2, 2);
      drawBayerPixelLight(ctx, ox, oy, isSub ? 9 : 6, 'rgba(94, 234, 212, 0.44)', 0.24 + cozyGlow * 0.22);
    }

    if (isSub && v.chatTimer > 0) {
      const bx = Math.round(drawX + 7);
      const by = Math.round(drawY - size * 0.55 - 6);
      const bd = isOcean ? '#0a161d' : '#261e15';
      if (v.job === 'entertainer') {
        // 像素音符气泡
        drawOutlinedRect(ctx, bx - 4, by - 4, 9, 8, isOcean ? '#f0fdfa' : '#fffbeb', bd);
        const noteC = isOcean ? '#0d9488' : '#d97706';
        px(ctx, bx - 1, by - 2, noteC, 3, 1);
        px(ctx, bx - 1, by - 2, noteC, 1, 4);
        px(ctx, bx - 2, by + 1, noteC, 2, 2);
        px(ctx, bx + 1, by - 1, noteC, 1, 3);
      } else if (v.job === 'scribe') {
        // 灵感星芒
        px(ctx, bx, by - 2, bd, 3, 7);
        px(ctx, bx - 2, by, bd, 7, 3);
        px(ctx, bx + 1, by - 1, isOcean ? '#5eead4' : '#fef08a', 1, 5);
        px(ctx, bx - 1, by + 1, isOcean ? '#5eead4' : '#fef08a', 5, 1);
      } else if (v.job === 'banker') {
        // 金币/珠贝核算闪光气泡
        drawOutlinedRect(ctx, bx - 4, by - 3, 9, 7, isOcean ? '#f0fdfa' : '#fefce8', bd);
        px(ctx, bx - 1, by - 1, isOcean ? '#14b8a6' : '#f59e0b', 3, 3);
        px(ctx, bx, by, '#fef9c3', 1, 1);
      } else {
        drawOutlinedRect(ctx, bx - 4, by - 3, 9, 6, isOcean ? '#f0fdfa' : '#fffbeb', bd);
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
    const pop = Math.max(1, Math.min(18, Math.floor(state.pop || 1)));

    const activeZones = ['foundry', 'farmland', 'frontier', 'harbor'].filter(z => isZoneOpen(z, state));
    const routes = activeZones.length ? activeZones : ['foundry'];
    const bundleMap = { foundry: 'bronze', farmland: 'grain', frontier: 'ore', harbor: 'cargo' };

    while (overviewVillagers.length < pop) {
      const idx = overviewVillagers.length;
      const rz = routes[idx % routes.length];
      const pts = layout.roads[rz] || [[208, 118], [98, 68]];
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
        carry: goingBack ? (bundleMap[rz] || 'bronze') : null,
        flipX: false,
        jumpTimer: 0,
        seed: idx * 1.37 + 0.5,
        dustTimer: Math.random() * 0.4
      });
    }
    if (overviewVillagers.length > pop) overviewVillagers.length = pop;

    const sessileAnchors = [
      [184, 114], [232, 114], [190, 134], [228, 134],
      [96, 68], [120, 76], [166, 98]
    ];
    if (isZoneOpen('farmland', state)) sessileAnchors.push([104, 162], [84, 178], [164, 148]);
    if (isZoneOpen('frontier', state)) sessileAnchors.push([312, 74], [336, 82], [250, 102]);
    if (isZoneOpen('harbor', state)) sessileAnchors.push([308, 162], [332, 172], [256, 138]);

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
        const resetPts = layout.roads[v.routeZone] || [[208, 118], [98, 68]];
        v.wpIdx = 1; v.dir = 1;
        v.x = resetPts[0][0] + (Math.random() - 0.5) * 14;
        v.y = resetPts[0][1] + (Math.random() - 0.5) * 10;
        v.carry = null;
      }
      const pts = layout.roads[v.routeZone] || [[208, 118], [98, 68]];
      const target = pts[Math.max(0, Math.min(pts.length - 1, v.wpIdx))];
      const tx = target[0] + Math.sin(v.seed * 4) * 5;
      const ty = target[1] + Math.cos(v.seed * 3) * 4;
      const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);

      if (d <= 2.5) {
        v.wpIdx += v.dir;
        if (v.wpIdx >= pts.length) {
          v.wpIdx = pts.length - 2; v.dir = -1;
          v.carry = bundleMap[v.routeZone] || 'bronze';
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
          v.dustTimer = 0.52 + Math.random() * 0.35;
          if (loco === 'walk') {
            fxParticles.push({
              zone: 'overview', x: v.x, y: v.y + 6, vx: -dx / d * 3, vy: -3, grav: 0,
              color: '#d6c4a0', size: 1, shape: 'pixel', age: 0, life: 0.30
            });
          } else if (loco === 'swim') {
            fxParticles.push({
              zone: 'overview', x: v.x, y: v.y, vx: 0, vy: -10, grav: 0,
              color: '#ccfbf1', size: 1, shape: 'bubble', age: 0, life: 0.52
            });
          }
        }
      }
    }
  }

  function desiredZoneRoster(zoneId, state) {
    const j = (state && state.jobs) || {};
    const b = (state && state.buildings) || {};
    const pop = Math.max(0, state ? (state.pop || 0) : 0);
    const list = [];

    if (zoneId === 'acropolis') {
      const bankN = Math.min(2, (j.banker || 0) || (((b.treasury_bank || 0) > 0 || (b.market_plaza || 0) > 0) ? 1 : 0));
      for (let i = 0; i < bankN; i++) list.push({ job: 'banker', role: i === 0 ? 'bank' : 'market' });
      const scrN = Math.min(2, (j.scribe || 0) || ((b.scribe_library || 0) > 0 ? 1 : 0));
      for (let i = 0; i < scrN; i++) list.push({ job: 'scribe', role: 'library' });
      const entN = Math.min(2, (j.entertainer || 0) || ((b.amphitheatre || 0) > 0 ? 1 : 0));
      for (let i = 0; i < entN; i++) list.push({ job: 'entertainer', role: 'theatre' });
      const solN = Math.min(2, j.soldier || 0);
      for (let i = 0; i < solN; i++) list.push({ job: 'soldier', role: 'patrol' });
      if (list.length < 2 && pop > 0) {
        const fill = Math.min(2, pop) - list.length;
        for (let i = 0; i < fill; i++) list.push({ job: 'farmer', role: 'plaza' });
      }
    } else if (zoneId === 'foundry') {
      const smN = Math.min(3, (j.smelter || 0) || ((b.bronze_foundry || 0) > 0 ? 1 : 0));
      for (let i = 0; i < smN; i++) list.push({ job: 'smelter', role: i === 2 && (b.high_furnace || 0) > 0 ? 'furnace' : 'foundry' });
      const artN = Math.min(3, (j.artisan || 0) || ((b.brick_kiln || 0) > 0 ? 1 : 0));
      for (let i = 0; i < artN; i++) list.push({ job: 'artisan', role: i % 2 === 0 ? 'kiln' : 'textile' });
      if (list.length === 0 && pop > 0) {
        list.push({ job: 'lumberjack', role: 'haul' });
        if (pop >= 2) list.push({ job: 'miner', role: 'foundry' });
      }
    } else if (zoneId === 'farmland') {
      const activePlots = getFarmlandActivePlots(state);
      const hasGranary = (b.silo_granary || 0) > 0;
      const n = Math.min(6, Math.max(activePlots > 0 && pop > 0 ? 1 : 0, j.farmer || 0));
      for (let i = 0; i < n; i++) {
        list.push({ job: 'farmer', role: (hasGranary && i % 3 === 2) ? 'haul' : (i % 2 === 0 ? 'hoe' : 'water') });
      }
    } else if (zoneId === 'harbor') {
      const lumN = Math.min(3, (j.lumberjack || 0) || (pop > 0 ? 1 : 0));
      for (let i = 0; i < lumN; i++) list.push({ job: 'lumberjack', role: i % 2 === 0 ? 'haul' : 'wharf' });
      const bankN = Math.min(2, (j.banker || 0) || ((b.harbor_wharf || 0) > 0 ? 1 : 0));
      for (let i = 0; i < bankN; i++) list.push({ job: 'banker', role: i === 1 && (b.spy_guild || 0) > 0 ? 'spy' : 'wharf' });
    } else if (zoneId === 'frontier') {
      const minN = Math.min(4, (j.miner || 0) || (pop > 0 ? 1 : 0));
      for (let i = 0; i < minN; i++) list.push({ job: 'miner', role: i % 2 === 0 ? 'copper' : 'tin' });
      const solN = Math.min(3, (j.soldier || 0) || ((b.bronze_barracks || 0) > 0 ? 1 : 0));
      for (let i = 0; i < solN; i++) list.push({ job: 'soldier', role: i === 2 && (b.city_wall || 0) > 0 ? 'wall' : 'drill' });
    }
    return list;
  }

  function makeSubVillager(zoneId, spec, idx, isOcean) {
    let x = 208, y = 132;
    if (zoneId === 'acropolis') {
      const L = getSubLayout('acropolis', isOcean);
      if (spec.role === 'bank') { x = L.bankPos[0] + 24; y = L.bankPos[1] + 6; }
      else if (spec.role === 'market') { x = L.marketPos[0] - 24; y = L.marketPos[1] + 6; }
      else if (spec.role === 'library') { x = L.libraryPos[0] + 24 + idx * 8; y = L.libraryPos[1] + 12; }
      else if (spec.role === 'theatre') { x = L.theatrePos[0] + (idx % 2 === 0 ? -24 : 24); y = L.theatrePos[1] - 12; }
      else if (spec.role === 'patrol') { const pt = L.guardPatrol[idx % L.guardPatrol.length]; x = pt[0]; y = pt[1]; }
      else {
        const ang = idx * 1.8 + 0.6;
        x = L.centerPos[0] + Math.cos(ang) * 34;
        y = L.centerPos[1] + Math.sin(ang) * 20;
      }
    } else if (zoneId === 'foundry') {
      const L = getSubLayout('foundry', isOcean);
      if (spec.role === 'foundry') { x = L.foundryPos[0] + 28 + (idx % 2) * 12; y = L.foundryPos[1] + 2; }
      else if (spec.role === 'kiln') { x = L.kilnPos[0] - 28; y = L.kilnPos[1] + 2; }
      else if (spec.role === 'furnace') { x = L.furnacePos[0] + 26; y = L.furnacePos[1] + 16; }
      else if (spec.role === 'textile') { x = L.textilePos[0] + 32; y = L.textilePos[1] - 6; }
      else { x = 208 + (idx % 2 === 0 ? -16 : 16); y = 128; }
    } else if (zoneId === 'farmland') {
      const plots = BRONZE_LAYOUTS.map_bronze_farmland.cropPlots;
      const p = plots[idx % plots.length];
      x = spec.role === 'haul' ? 148 : p.cx;
      y = 114 + (idx % 2 === 0 ? -4 : 6);
    } else if (zoneId === 'harbor') {
      const L = getSubLayout('harbor', isOcean);
      if (spec.role === 'spy') { x = L.spyPos[0] - 12; y = L.spyPos[1] + 14; }
      else if (spec.role === 'haul') { x = L.crateSlots[0][0] + 18; y = L.crateSlots[0][1] + 4; }
      else { x = L.wharfPos[0] + (idx % 2 === 0 ? -24 : 24); y = L.wharfPos[1] + 14; }
    } else if (zoneId === 'frontier') {
      const L = getSubLayout('frontier', isOcean);
      if (spec.role === 'copper') { x = L.copperVein.x + 18 + (idx % 2) * 14; y = 116 + (idx % 2) * 10; }
      else if (spec.role === 'tin') { x = L.tinVein.x + (idx % 2 === 0 ? -14 : 16); y = 124 + (idx % 2) * 10; }
      else if (spec.role === 'wall') { x = L.wallPos[0] - 24; y = L.wallPos[1] - 10; }
      else { x = L.barracksPos[0] + 38 + (idx % 2) * 14; y = L.barracksPos[1] - 4; }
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
    const roster = desiredZoneRoster(zoneId, state);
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
        next.push(makeSubVillager(zoneId, spec, i, isOcean));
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
      v.workPhase += dt * (v.job === 'smelter' || v.job === 'miner' ? 7.0 : 5.6);
      const curSin = Math.sin(v.workPhase);
      const struck = prevSin < 0.7 && curSin >= 0.7;

      if (raidHere && v.job === 'soldier') {
        const L = getSubLayout(zoneId, isOcean);
        const rp = L.raidPos || [240, 154];
        const dx = rp[0] - 24 - v.x, dy = rp[1] + (i - 0.5) * 12 - v.y;
        const d = Math.hypot(dx, dy);
        if (d > 4 && loco !== 'sessile') {
          v.x += (dx / d) * 38 * dt; v.y += (dy / d) * 38 * dt;
          v.phase += dt * 11;
        }
        v.flipX = false;
        v.taskText = '列阵迎击来敌！';
        if (struck) {
          spawnFxBurst(zoneId, v.x + 14, v.y - 4, ['#fef08a', '#fb7185', '#ffffff'], 4, { spdMin: 18, spdSpan: 24, life: 0.3 });
        }
        continue;
      }

      if (zoneId === 'acropolis') {
        const L = getSubLayout('acropolis', isOcean);
        if (v.role === 'bank') {
          v.flipX = v.x > L.bankPos[0];
          v.taskText = isOcean ? '核算珠贝商税' : '核算城邦税账';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 3; v.chatTimer = 1.6; }
        } else if (v.role === 'market') {
          v.flipX = v.x > L.marketPos[0];
          v.taskText = isOcean ? '巡检暖流广场' : '巡视集市货摊';
        } else if (v.role === 'library') {
          v.taskText = isOcean ? '镌刻潮汐铭典' : '编目泥板典籍';
          if (loco !== 'sessile') {
            const pxX = L.libraryPos[0] + 24 + Math.cos(t * 0.6 + v.seed) * 14;
            const pyY = L.libraryPos[1] + 12 + Math.sin(t * 0.6 + v.seed) * 6;
            const k = 1 - Math.exp(-dt * 4.0);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k; v.y += (pyY - v.y) * k; v.phase += dt * 5;
          }
          if (v.stateTimer <= 0) {
            v.stateTimer = 4.2 + Math.random() * 3;
            v.chatTimer = 1.7;
            spawnFxBurst('acropolis', v.x, v.y - 16, ['#fef08a', '#99f6e4'], 3, { shape: 'star', spdMin: 8, spdSpan: 12, vyBias: -14, grav: 0, life: 0.62 });
          }
        } else if (v.role === 'theatre') {
          v.flipX = v.x > L.theatrePos[0];
          v.taskText = isOcean ? '排演深海声波和鸣' : '奏乐排演城邦史诗';
          if (v.stateTimer <= 0) {
            v.stateTimer = 3.8 + Math.random() * 3;
            v.chatTimer = 1.6;
            spawnFxBurst('acropolis', v.x, v.y - 14, isOcean ? ['#5eead4', '#fef9c3'] : ['#fde047', '#fb923c'], 3, { shape: 'star', spdMin: 8, spdSpan: 12, vyBias: -16, grav: 0, life: 0.60 });
          }
        } else if (v.role === 'patrol') {
          const pt = L.guardPatrol[Math.floor((t * 0.35 + i) % L.guardPatrol.length)];
          v.taskText = isOcean ? '持青铜戟巡卫王庭' : '持青铜矛巡守王庭';
          if (loco !== 'sessile') {
            const dx = pt[0] - v.x, dy = pt[1] - v.y, d = Math.hypot(dx, dy);
            if (d > 2) { v.x += (dx / d) * 20 * dt; v.y += (dy / d) * 20 * dt; v.flipX = dx < 0; v.phase += dt * 7; }
          }
        } else {
          v.flipX = v.x > L.centerPos[0];
          v.taskText = isOcean ? '往来礁邦中枢广场' : '往来城邦王庭广场';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 4; v.chatTimer = 1.6; }
        }
      } else if (zoneId === 'foundry') {
        const L = getSubLayout('foundry', isOcean);
        if (v.role === 'foundry' || v.role === 'furnace') {
          const tgt = v.role === 'furnace' ? L.furnacePos : L.foundryPos;
          v.flipX = v.x > tgt[0];
          v.taskText = isOcean ? '操控热泉裂隙浇铸合金' : '鼓风浇铸青铜锭';
          if (struck) {
            spawnFxBurst('foundry', tgt[0] + (Math.random() - 0.5) * 8, tgt[1] - 12,
              isOcean ? ['#5eead4', '#fef9c3', '#ccfbf1'] : ['#fef08a', '#fb923c', '#f97316'],
              3, { spdMin: 16, spdSpan: 24, vyBias: -24, life: 0.34 });
          }
        } else if (v.role === 'kiln' || v.role === 'textile') {
          const tgt = v.role === 'textile' ? L.textilePos : L.kilnPos;
          v.flipX = v.x > tgt[0];
          v.taskText = v.role === 'textile'
            ? (isOcean ? '织造发光藻锦' : '踏机精纺细布')
            : (isOcean ? '凝结耐压玄武砖' : '出窑整备硬砖');
          if (struck) {
            spawnFxBurst('foundry', tgt[0] + (Math.random() - 0.5) * 8, tgt[1] - 10,
              isOcean ? ['#99f6e4', '#5eead4'] : ['#fed7aa', '#fde047'], 2, { spdMin: 10, spdSpan: 16, vyBias: -16, life: 0.34 });
          }
        } else if (loco !== 'sessile') {
          const toYard = v.carry != null;
          const tx = toYard ? L.ingotSlots[0][0] : L.foundryPos[0] + 24;
          const ty = toYard ? L.ingotSlots[0][1] - 4 : L.foundryPos[1];
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = isOcean ? '搬运合金坯锭' : '搬运青铜坯锭';
          if (d < 4) v.carry = toYard ? null : 'bronze';
          else { v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt; v.flipX = dx < 0; v.phase += dt * 7.5; }
        }
      } else if (zoneId === 'farmland') {
        const L = BRONZE_LAYOUTS.map_bronze_farmland;
        const activePlotCount = Math.max(1, getFarmlandActivePlots(state));
        const plot = L.cropPlots[i % activePlotCount];
        if (v.role === 'haul' && loco !== 'sessile') {
          const toGran = v.carry != null;
          const tx = toGran ? L.storagePad.steps[0] : plot.cx;
          const ty = toGran ? L.storagePad.steps[1] : 114;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = toGran
            ? (isOcean ? '运送藻贝入承压仓' : '运送新粮入砖仓')
            : (isOcean ? '巡庄采收藻贝' : '巡田收割谷穗');
          if (d < 3.5) v.carry = toGran ? null : 'grain';
          else { v.x += (dx / d) * 24 * dt; v.y += (dy / d) * 24 * dt; v.flipX = dx < 0; v.phase += dt * 8; }
        } else {
          const targetX = plot.cx + (i % 2 === 0 ? -12 : 12);
          const targetY = plot.row === 0 ? 105 : 122;
          if (loco !== 'sessile') {
            const dx = targetX - v.x, dy = targetY - v.y, d = Math.hypot(dx, dy);
            if (d > 2) { v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt; v.flipX = dx < 0; v.phase += dt * 7; }
            else v.flipX = v.x > plot.cx;
          }
          v.taskText = v.role === 'water'
            ? (isOcean ? '引流灌溉潮汐藻庄' : '引渠灌溉青铜良田')
            : (isOcean ? '铜刃翻培藻庄' : '青铜犁深耕沃土');
          if (struck) {
            spawnFxBurst('farmland', plot.cx + (Math.random() - 0.5) * 14, plot.cy,
              v.role === 'water' ? ['#38bdf8', '#bae6fd'] : (isOcean ? ['#5eead4', '#99f6e4'] : ['#d97706', '#fef08a']),
              2, { spdMin: 8, spdSpan: 14, vyBias: -14, life: 0.34 });
          }
        }
      } else if (zoneId === 'harbor') {
        const L = getSubLayout('harbor', isOcean);
        if (v.role === 'haul' && loco !== 'sessile') {
          const toCrates = v.carry != null;
          const tx = toCrates ? L.crateSlots[0][0] + 16 : L.wharfPos[0] + 24;
          const ty = toCrates ? L.crateSlots[0][1] : L.wharfPos[1] + 18;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = isOcean ? '装卸洋流商货运箱' : '装卸商船货箱入栈';
          if (d < 4) v.carry = toCrates ? null : 'cargo';
          else { v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt; v.flipX = dx < 0; v.phase += dt * 7.5; }
        } else if (v.role === 'spy') {
          v.flipX = v.x > L.spyPos[0];
          v.taskText = isOcean ? '接收暗流商道密报' : '接洽商队密探情报';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 3; v.chatTimer = 1.6; }
        } else {
          v.flipX = v.x > L.wharfPos[0];
          v.taskText = isOcean ? '调度洋流货运商舟' : '核验码头商路清单';
        }
      } else if (zoneId === 'frontier') {
        const L = getSubLayout('frontier', isOcean);
        if (v.role === 'copper' || v.role === 'tin') {
          const vein = v.role === 'tin' ? L.tinVein : L.copperVein;
          v.flipX = v.x > vein.x;
          v.taskText = v.role === 'tin'
            ? (isOcean ? '撬采海岭锡砂脉' : '挥镐开采银白锡脉')
            : (isOcean ? '撬采热泉铜矿脉' : '挥镐开采孔雀石铜脉');
          if (struck) {
            const cols = v.role === 'tin' ? ['#e2e8f0', '#94a3b8', '#ffffff'] : ['#2dd4bf', '#5eead4', '#fef08a'];
            spawnFxBurst('frontier', vein.x + (Math.random() - 0.5) * 14, vein.y + 14, cols, 3, { spdMin: 14, spdSpan: 22, vyBias: -18, life: 0.34 });
          }
        } else if (v.role === 'wall') {
          v.taskText = isOcean ? '巡守玄武防务礁壁' : '巡守边塞城邦砖墙';
          if (loco !== 'sessile') {
            const pxX = L.wallPos[0] - 20 + Math.sin(t * 0.7 + v.seed) * 24;
            const pyY = L.wallPos[1] - 14 + Math.cos(t * 0.5 + v.seed) * 6;
            const k = 1 - Math.exp(-dt * 4.0);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k; v.y += (pyY - v.y) * k; v.phase += dt * 6;
          }
        } else {
          v.taskText = isOcean ? '操练深海礁甲阵列' : '演练青铜矛盾军阵';
          if (loco !== 'sessile') {
            const pxX = L.barracksPos[0] + 46 + Math.sin(t * 0.9 + v.seed) * 18;
            const pyY = L.barracksPos[1] - 4 + Math.cos(t * 0.7 + v.seed) * 8;
            const k = 1 - Math.exp(-dt * 4.2);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k; v.y += (pyY - v.y) * k; v.phase += dt * 7;
          }
        }
      }
    }
  }

  // =========================================================================
  // 7. 后台动态模拟（农田成熟与害虫、港口商船航行、交互闪光衰减）
  // =========================================================================
  function samplePolyline(pts, u) {
    if (!pts || pts.length < 2) return { x: 260, y: 180, dx: -1, dy: 0 };
    const clamped = clamp01(u);
    const totalSeg = pts.length - 1;
    const scaled = clamped * totalSeg;
    const idx = Math.min(totalSeg - 1, Math.floor(scaled));
    const local = scaled - idx;
    const a = pts[idx], b = pts[idx + 1];
    return {
      x: a[0] + (b[0] - a[0]) * local,
      y: a[1] + (b[1] - a[1]) * local,
      dx: b[0] - a[0],
      dy: b[1] - a[1]
    };
  }

  function stepSceneDynamics(dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const season = (viewData && viewData.season) || { id: 'spring' };
    const isOcean = !!profile.isAquatic;
    const b = (state && state.buildings) || {};

    sceneSim.canalSplash = Math.max(0, sceneSim.canalSplash - dt);
    sceneSim.granaryFlash = Math.max(0, sceneSim.granaryFlash - dt);
    sceneSim.wonderPulse = Math.max(0, sceneSim.wonderPulse - dt);
    sceneSim.taxFlash = Math.max(0, sceneSim.taxFlash - dt);
    sceneSim.marketFlash = Math.max(0, sceneSim.marketFlash - dt);
    sceneSim.festivalFlash = Math.max(0, sceneSim.festivalFlash - dt);
    sceneSim.foundryFlare = Math.max(0, sceneSim.foundryFlare - dt);
    sceneSim.kilnFlash = Math.max(0, sceneSim.kilnFlash - dt);
    sceneSim.wharfFlash = Math.max(0, sceneSim.wharfFlash - dt);
    sceneSim.spyFlash = Math.max(0, sceneSim.spyFlash - dt);
    sceneSim.oreFlash = Math.max(0, sceneSim.oreFlash - dt);
    sceneSim.drillFlash = Math.max(0, sceneSim.drillFlash - dt);
    sceneSim.wallFlash = Math.max(0, sceneSim.wallFlash - dt);
    sceneSim.raidHitFlash = Math.max(0, sceneSim.raidHitFlash - dt);

    // 1. 农田 6 块作物生长
    const activePlots = getFarmlandActivePlots(state);
    const canalMult = (state && state.canalBoostTimer > 0 ? 1.65 : 1.0) * (1 + (b.irrigated_estate || 0) * 0.14);
    const seasonSpeed = season.id === 'winter' ? 0.55 : (season.id === 'autumn' ? 1.25 : 1.0);
    for (let i = 0; i < sceneSim.farmPlots.length; i++) {
      const ps = sceneSim.farmPlots[i];
      ps.harvestFlash = Math.max(0, ps.harvestFlash - dt);
      if (i < activePlots && ps.growth < 1) {
        ps.growth = Math.min(1, ps.growth + dt * 0.044 * canalMult * seasonSpeed);
      }
    }

    // 2. 良田害虫 / 噬藻海胆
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

    // 3. 河港商船 / 洋流货运商舟沿航道巡航与靠泊
    const hL = getSubLayout('harbor', isOcean);
    for (let i = 0; i < sceneSim.ships.length; i++) {
      const sh = sceneSim.ships[i];
      sh.boost = Math.max(0, sh.boost - dt);
      if (sh.pause > 0) {
        sh.pause = Math.max(0, sh.pause - dt);
      } else {
        const spd = (0.055 + (sh.boost > 0 ? 0.11 : 0)) * (i === 0 ? 1.0 : 0.88);
        const prevU = sh.u;
        sh.u += sh.dir * spd * dt;
        if ((prevU < 0.48 && sh.u >= 0.48) || (prevU > 0.52 && sh.u <= 0.52)) {
          sh.pause = 2.6;
        }
        if (sh.u >= 0.96) { sh.u = 0.96; sh.dir = -1; }
        else if (sh.u <= 0.04) { sh.u = 0.04; sh.dir = 1; }
      }
      const pos = samplePolyline(hL.shipPath, sh.u);
      sh.x = pos.x;
      sh.y = pos.y + (i === 1 ? 8 : 0);
      sh.flipX = (pos.dx * sh.dir) < 0;
    }

    // 4. 活跃商队（车队 / 深海洋流商队）沿总览商道与王庭商街往返巡游
    const ovLayout = getOverviewLayout(profile);
    const overviewCaravanPath = isZoneOpen('harbor', state)
      ? (ovLayout.roads.harbor || [[208, 120], [312, 166]])
      : (ovLayout.roads.foundry || [[208, 120], [104, 72]]);
    const acropolisCaravanPath = [[92, 148], [208, 142], [322, 148]];
    const hasCaravans = ((viewData && viewData.tradeCount > 0) || (b.market_plaza || 0) > 0 || (b.harbor_wharf || 0) > 0);
    for (let i = 0; i < sceneSim.caravans.length; i++) {
      const cv = sceneSim.caravans[i];
      const path = cv.route === 'acropolis' ? acropolisCaravanPath : overviewCaravanPath;
      if (cv.pause > 0) {
        cv.pause = Math.max(0, cv.pause - dt);
      } else {
        cv.u += cv.dir * (0.052 + i * 0.012) * dt;
        if (cv.u >= 0.95) { cv.u = 0.95; cv.dir = -1; cv.pause = 1.6; }
        else if (cv.u <= 0.05) { cv.u = 0.05; cv.dir = 1; cv.pause = 1.6; }
      }
      const pos = samplePolyline(path, cv.u);
      cv.x = pos.x;
      cv.y = pos.y;
      cv.flipX = (pos.dx * cv.dir) < 0;
      if (hasCaravans && cv.pause <= 0) {
        cv.dustTimer -= dt;
        if (cv.dustTimer <= 0) {
          cv.dustTimer = 0.45 + Math.random() * 0.35;
          const zTarget = cv.route === 'acropolis' ? 'acropolis' : 'overview';
          if (activeZone === zTarget) {
            fxParticles.push({
              zone: zTarget,
              x: cv.x + (cv.flipX ? 6 : -6),
              y: cv.y + 4,
              vx: cv.flipX ? 4 : -4,
              vy: isOcean ? -9 : -3,
              grav: 0,
              color: isOcean ? '#99f6e4' : '#d6c4a0',
              size: 1,
              shape: isOcean ? 'bubble' : 'pixel',
              age: 0,
              life: isOcean ? 0.55 : 0.32
            });
          }
        }
      }
    }

    // 5. 四季自然生灵（飞鸟群 / 游鱼群 / 荧光水母）平滑巡游
    for (let i = 0; i < sceneSim.wildlife.length; i++) {
      const w = sceneSim.wildlife[i];
      w.x += w.vx * dt;
      w.y += (w.vy + Math.sin(t * 1.1 + w.phase) * 1.4) * dt;
      if (w.x > WORLD_W + 26) w.x = -24;
      else if (w.x < -26) w.x = WORLD_W + 24;
      if (w.kind === 'bird') {
        if (w.y < 14) w.y = 14;
        else if (w.y > 96) w.y = 96;
      } else if (w.kind === 'jelly') {
        if (w.y < 24) w.y = WORLD_H - 36;
        else if (w.y > WORLD_H - 28) w.y = 30;
      } else {
        if (w.y < 38) w.y = 38;
        else if (w.y > WORLD_H - 22) w.y = WORLD_H - 22;
      }
    }
  }

  function getOverviewZoneAlert(zoneId, state, viewData) {
    if (!isZoneOpen(zoneId, state)) return null;
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const raid = viewData && viewData.raid;
    if (raid && raid.phase !== 'none' && raid.zone === zoneId) {
      return { text: raid.phase === 'warn' ? `⚠ 预警:${raid.name}` : '⚔ 袭扰! 击退', tone: 'danger' };
    }
    if (zoneId === 'farmland') {
      const activeN = getFarmlandActivePlots(state);
      if (activeN <= 0) return null;
      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activeN) {
        return { text: isOcean ? '🟣 清除噬藻海胆' : '🐛 田间除害', tone: 'warn' };
      }
      if (sceneSim.farmPlots.slice(0, activeN).some(p => p.growth >= 0.85)) {
        return { text: isOcean ? '✨ 藻庄可收' : '✨ 良田熟收', tone: 'gold' };
      }
    } else if (zoneId === 'harbor') {
      if ((viewData && viewData.tradeCount > 0) || (state && state.buildings && state.buildings.harbor_wharf > 0)) {
        return { text: isOcean ? '🌊 商舟靠泊' : '⛵ 商船抵港', tone: 'teal' };
      }
    } else if (zoneId === 'frontier') {
      if (state && state.techs && state.techs.tin_prospecting) {
        return { text: isOcean ? '✨ 铜锡矿脉' : '✨ 铜锡双脉', tone: 'teal' };
      }
    }
    return null;
  }

  // =========================================================================
  // 8. 总览视图渲染（Overview — 全手绘精灵建筑 + 四阶奇观 + 商船/商队/生灵 + Y 深度排序）
  // =========================================================================
  function renderOverview(ctx, dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const layout = getOverviewLayout(profile);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const sw = computeSeasonWeights(viewData);
    const cozyGlow = sw.cozyGlow;
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const Z = layout.zones;
    const raid = viewData && viewData.raid;
    const hasRaid = !!(raid && raid.phase !== 'none');

    // 1. 地表微光：铜锡矿崖微闪 + 良田丰收微光 + 固着根须
    if (isZoneOpen('frontier', state) && (techs.tin_prospecting || (b.copper_tin_mine || 0) > 0)) {
      for (let i = 0; i < Z.frontier.oreGlints.length; i++) {
        const [ox, oy] = Z.frontier.oreGlints[i];
        const col = i === 1 ? '#e2e8f0' : '#5eead4';
        px(ctx, ox - 2, oy - 1, i === 1 ? '#64748b' : '#0d9488', 5, 3);
        px(ctx, ox - 1, oy - 1, col, 3, 2);
        if (Math.sin(t * 4.5 + i * 2.1) > 0.25) {
          px(ctx, ox, oy - 2, '#fef9c3', 1, 5);
          px(ctx, ox - 2, oy, '#fef9c3', 5, 1);
        }
      }
    }

    if (isZoneOpen('farmland', state) && getFarmlandActivePlots(state) > 0) {
      // 在建成良田/藻庄上点缀轻柔摇曳的成熟穗头或发光海藻气泡
      const fb = Z.farmland.fieldBounds;
      for (let k = 0; k < 10; k++) {
        const fx = fb[0] + 12 + (k * 13) % (fb[2] - fb[0] - 20);
        const fy = fb[1] + 10 + (k * 19) % (fb[3] - fb[1] - 18);
        const sway = Math.round(Math.sin(t * 2.8 + k * 1.4) * 1.2);
        if (isOcean) {
          px(ctx, fx + sway, fy - 2, '#5eead4', 1, 3);
          if (k % 3 === 0) px(ctx, fx, fy - 4 - Math.round((t * 8 + k * 3) % 6), '#ccfbf1', 1, 1);
        } else {
          px(ctx, fx + sway, fy - 2, '#eab308', 2, 2);
          px(ctx, fx + sway, fy - 3, '#fef08a', 1, 1);
        }
      }
    }

    // 海洋中央热泉微光
    if (isOcean && layout.ventPos) {
      const hasPlaza = computeZoneProgression('overview', state).flags.acropolis;
      drawAcropolisCenterpiece(ctx, layout.ventPos[0], layout.ventPos[1], t, true, cozyGlow, hasPlaza);
    }

    updateOverviewVillagers(dt, t, state, viewData);
    const loco = getSpeciesLocomotion(viewData.species, profile);
    if (loco === 'sessile') {
      for (const rz of ['foundry', 'farmland', 'frontier', 'harbor']) {
        if (!isZoneOpen(rz, state)) continue;
        const pts = layout.roads[rz];
        if (!pts || pts.length < 2) continue;
        drawSessileTendril(ctx, pts[0][0], pts[0][1], pts[pts.length - 1][0], pts[pts.length - 1][1], t, rz.length * 1.9, profile);
      }
    }

    // 2. 统一 Y 深度排序队列
    const drawables = [];
    let seq = 0;
    const pushEntity = (footY, fn) => drawables.push({ y: footY, order: seq++, draw: fn });

    // 2a. 王庭中心区：四阶奇观 + 柱廊庭院/夯砖民居 + 书库 + 神庙 + 司库 + 集市 + 剧场
    const aZ = Z.acropolis;
    if (techs.ziggurat_blueprint || ws >= 1) {
      pushEntity(aZ.wonderPos[1], () => drawBronzeWonder(ctx, aZ.wonderPos[0], aZ.wonderPos[1], ws, t, isOcean, cozyGlow, true, false));
    }
    if ((b.scribe_library || 0) > 0) {
      pushEntity(aZ.libraryPos[1], () => drawBronzeLibrarySprite(ctx, aZ.libraryPos[0], aZ.libraryPos[1], t, isOcean, cozyGlow, 0.44));
    }
    if ((b.sun_temple || 0) > 0) {
      pushEntity(aZ.templePos[1], () => drawBronzeTempleSprite(ctx, aZ.templePos[0], aZ.templePos[1], t, isOcean, cozyGlow, (state && state.festivalTimer > 0), 0.44));
    }
    if ((b.treasury_bank || 0) > 0) {
      pushEntity(aZ.bankPos[1], () => drawBronzeBankSprite(ctx, aZ.bankPos[0], aZ.bankPos[1], t, isOcean, cozyGlow, 0, 0.42));
    }
    if ((b.market_plaza || 0) > 0) {
      pushEntity(aZ.marketPos[1], () => drawBronzeMarketSprite(ctx, aZ.marketPos[0], aZ.marketPos[1], t, isOcean, cozyGlow, 0, 0.42));
    }
    if ((b.amphitheatre || 0) > 0) {
      pushEntity(aZ.theatrePos[1], () => drawBronzeTheatreSprite(ctx, aZ.theatrePos[0], aZ.theatrePos[1], t, isOcean, cozyGlow, (state && state.festivalTimer > 0), 0, 0.44));
    }

    const hSlots = aZ.houseSlots;
    const villaN = Math.min(hSlots.length, b.courtyard_villa || 0);
    const houseN = Math.min(hSlots.length - villaN, b.mudbrick_house || 0);
    for (let i = 0; i < villaN; i++) {
      const [hx, hy] = hSlots[i];
      pushEntity(hy, () => drawBronzeHouseSprite(ctx, hx, hy, true, isOcean, cozyGlow, 0.42));
    }
    for (let i = 0; i < houseN; i++) {
      const [hx, hy] = hSlots[villaN + i];
      pushEntity(hy, () => drawBronzeHouseSprite(ctx, hx, hy, false, isOcean, cozyGlow, 0.44));
    }

    // 2b. 青铜铸坊区
    const fnZ = Z.foundry;
    if ((b.high_furnace || 0) > 0) {
      pushEntity(fnZ.furnacePos[1], () => drawBronzeFurnaceSprite(ctx, fnZ.furnacePos[0], fnZ.furnacePos[1], t, isOcean, cozyGlow, (state && state.foundryBoostTimer > 0), 0.46));
    }
    if ((b.bronze_foundry || 0) > 0) {
      pushEntity(fnZ.foundryPos[1], () => drawBronzeFoundrySprite(ctx, fnZ.foundryPos[0], fnZ.foundryPos[1], t, isOcean, cozyGlow, (state && state.foundryBoostTimer > 0), 0, 0.44));
      pushEntity(fnZ.ingotsPos[1], () => drawBuildingSprite(ctx, 'bld_b_prop_ingots', fnZ.ingotsPos[0], fnZ.ingotsPos[1], 0.46, { isOcean }));
    }
    if ((b.brick_kiln || 0) > 0) {
      pushEntity(fnZ.kilnPos[1], () => drawBronzeKilnSprite(ctx, fnZ.kilnPos[0], fnZ.kilnPos[1], t, isOcean, cozyGlow, 0, 0.44));
    }
    if ((b.textile_hall || 0) > 0) {
      pushEntity(fnZ.textilePos[1], () => drawBronzeTextileSprite(ctx, fnZ.textilePos[0], fnZ.textilePos[1], t, isOcean, cozyGlow, 0.44));
    }

    // 2c. 灌溉良田 / 潮汐藻庄
    if (isZoneOpen('farmland', state) && (b.silo_granary || 0) > 0) {
      const [gx, gy] = Z.farmland.granaryPos;
      pushEntity(gy, () => drawBronzeGranarySprite(ctx, gx, gy, isOcean, cozyGlow, 0, 0.46));
    }

    // 2d. 铜锡矿堡 / 海岭矿堡
    if (isZoneOpen('frontier', state)) {
      if ((b.copper_tin_mine || 0) > 0) {
        pushEntity(Z.frontier.minePos[1], () => drawBronzeMineSprite(ctx, Z.frontier.minePos[0], Z.frontier.minePos[1], t, isOcean, cozyGlow, 0.46));
      }
      if ((b.bronze_barracks || 0) > 0) {
        pushEntity(Z.frontier.barracksPos[1], () => drawBronzeBarracksSprite(ctx, Z.frontier.barracksPos[0], Z.frontier.barracksPos[1], t, isOcean, cozyGlow, (state && state.drillBoostTimer > 0), 0, 0.45));
      }
      if ((b.city_wall || 0) > 0) {
        pushEntity(Z.frontier.wallPos[1], () => drawBronzeWallSprite(ctx, Z.frontier.wallPos[0], Z.frontier.wallPos[1], t, isOcean, cozyGlow, hasRaid && raid.zone === 'frontier', 0, 0.44));
      }
    }

    // 2e. 河港商栈 / 洋流商栈 + 微型航行商船/商舟
    if (isZoneOpen('harbor', state)) {
      if ((b.harbor_wharf || 0) > 0) {
        pushEntity(Z.harbor.wharfPos[1], () => drawBronzeWharfSprite(ctx, Z.harbor.wharfPos[0], Z.harbor.wharfPos[1], t, isOcean, cozyGlow, 0, 0.46));
        pushEntity(Z.harbor.cratesPos[1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', Z.harbor.cratesPos[0], Z.harbor.cratesPos[1], 0.45, { isOcean }));
      }
      if ((b.spy_guild || 0) > 0) {
        pushEntity(Z.harbor.spyPos[1], () => drawBronzeSpySprite(ctx, Z.harbor.spyPos[0], Z.harbor.spyPos[1], t, isOcean, cozyGlow, 0, 0.42));
      }
      const shipSample = samplePolyline(Z.harbor.shipPath, sceneSim.ships[0].u);
      pushEntity(shipSample.y + 4, () => {
        drawMerchantShip(ctx, shipSample.x, shipSample.y, t, isOcean, cozyGlow, (shipSample.dx * sceneSim.ships[0].dir) < 0, 0.60, false);
      });
    }

    // 2f. 商路活跃车队 / 深海洋流护航商队
    if ((viewData && viewData.tradeCount > 0) || (b.market_plaza || 0) > 0 || (b.harbor_wharf || 0) > 0) {
      const cv = sceneSim.caravans[0];
      pushEntity(cv.y + 6, () => drawTradeCaravan(ctx, cv, t, isOcean, 0.64));
    }

    // 2g. 总览 23 物种小人
    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      pushEntity(v.y + 6, () => {
        drawSpeciesVillager(ctx, v, 15, t, viewData.species, profile, {
          isMoving: true,
          cozyGlow
        });
      });
    }

    drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
    for (let i = 0; i < drawables.length; i++) drawables[i].draw();

    // 2h. 四季自然生灵（飞鸟群 / 游鱼群 + 荧光水母）
    drawAmbientWildlife(ctx, t, isOcean, sw, 'overview');

    // 3. 袭扰敌群（严格按陆/海使用 spr_raider_land / spr_raider_ocean）
    if (hasRaid) {
      const rz = Z[raid.zone] || Z.acropolis;
      const rx = rz.x, ry = rz.y - 18;
      const bounce = Math.sin(t * 7) * 2;
      const raidKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
      drawBayerPixelLight(ctx, rx, ry, 22, 'rgba(244, 63, 94, 0.55)', 0.52);
      const drawn = drawEntitySprite(ctx, raidKey, rx, ry + bounce, isOcean ? 24 : 22, isOcean ? 22 : 24, {
        isOcean,
        flipX: Math.sin(t * 3) < 0,
        shadowRx: 9,
        shadowRy: 3,
        shadowYOff: 10
      });
      if (!drawn) drawOutlinedRect(ctx, rx - 7, ry - 7 + bounce, 14, 14, '#be123c', '#261e15');
    }

    // 4. 已开辟区域标牌 + 实时机会徽标（未开辟区域绝对零标牌、零脉冲！）
    for (const zid of ['acropolis', 'foundry', 'farmland', 'frontier', 'harbor']) {
      if (!isZoneOpen(zid, state)) continue;
      const z = Z[zid];
      const isHov = hoveredTarget && hoveredTarget.kind === 'zone' && hoveredTarget.id === zid;
      const label = (DATA && DATA.getZoneDisplayName)
        ? DATA.getZoneDisplayName(zid, state, profile)
        : ((profile.zoneNames && profile.zoneNames[zid]) || z.label);

      if (isHov) {
        ctx.save();
        ctx.strokeStyle = isOcean ? '#5eead4' : '#facc15';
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
  // 9. 五大子场景精细渲染（全手绘精灵 + Y 深度排序 + 严格按解锁状态显现）
  // =========================================================================
  function pushSubVillagersToQueue(drawables, seqRef, ctx, zoneId, villagers, t, viewData, tendrilFn) {
    const profile = viewData.profile || {};
    const species = viewData.species;
    const sw = computeSeasonWeights(viewData);
    const cozyGlow = sw.cozyGlow;
    for (let i = 0; i < villagers.length; i++) {
      const v = villagers[i];
      const idx = i;
      const isHov = hoveredTarget && hoveredTarget.kind === 'villager' && hoveredTarget.villagerId === v.id;
      const showTool = v.role !== 'haul' && v.role !== 'plaza';
      const tendrilTarget = tendrilFn ? tendrilFn(v, idx) : null;
      drawables.push({
        y: v.y + 10,
        order: seqRef.n++,
        draw: () => {
          drawSpeciesVillager(ctx, v, 24, t, species, profile, {
            isMoving: v.role === 'haul' || v.role === 'patrol' || v.role === 'library' || v.role === 'wall' || v.role === 'drill',
            showTool,
            tendrilTarget,
            isHovered: isHov,
            cozyGlow
          });
        }
      });
    }
  }

  function drawSubSceneRaiders(ctx, zoneId, t, viewData, rx, ry) {
    const raid = viewData && viewData.raid;
    if (!raid || raid.phase === 'none' || raid.zone !== zoneId) return;
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);
    const raidKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
    const offsets = [[0, 0], [22, -12], [18, 14]];
    drawBayerPixelLight(ctx, rx + 10, ry, 34, 'rgba(225, 29, 72, 0.55)', 0.55);
    for (let i = 0; i < offsets.length; i++) {
      const bx = rx + offsets[i][0] + Math.sin(t * 5 + i) * 3;
      const by = ry + offsets[i][1] + Math.abs(Math.sin(t * 7 + i)) * -2;
      const drawn = drawEntitySprite(ctx, raidKey, bx, by, isOcean ? 26 : 24, isOcean ? 24 : 26, {
        isOcean,
        flipX: true,
        shadowRx: 11,
        shadowRy: 3,
        shadowYOff: 12
      });
      if (!drawn) {
        drawPixelOvalShadow(ctx, bx, by + 12, 11, 3);
        drawOutlinedRect(ctx, bx - 8, by - 8, 16, 16, '#be123c', '#261e15');
      }
    }
    if (sceneSim.raidHitFlash > 0) drawBayerPixelLight(ctx, rx + 8, ry, 28, 'rgba(255,255,255,0.75)', 0.7);
    drawPixelPill(ctx, rx + 8, ry - 24, raid.phase === 'warn' ? `⚠ 逼近: ${raid.name}` : `⚔ 点击击退 ${raid.name}!`, {
      bg: '#fff1f2', border: '#be123c', fg: '#9f1239'
    });
  }

  function drawHotspotCue(ctx, x, y, r, label, isHov, showBadge, isOcean = false) {
    if (isHov) {
      ctx.save();
      ctx.strokeStyle = isOcean ? '#5eead4' : '#facc15';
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
        border: isHov ? '#b45309' : (isOcean ? '#0f766e' : '#92400e'),
        fg: isHov ? '#78350f' : (isOcean ? '#134e4a' : '#261e15')
      });
    }
  }

  function renderSubScene(ctx, zoneId, dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const sw = computeSeasonWeights(viewData);
    const cozyGlow = sw.cozyGlow;
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const raid = viewData && viewData.raid;
    const hasRaidHere = !!(raid && raid.phase !== 'none' && raid.zone === zoneId);
    const isFestival = !!(state && state.festivalTimer > 0);

    updateSubVillagers(zoneId, dt, t, state, viewData);
    const villagers = subVillagers[zoneId] || [];

    if (zoneId === 'acropolis') {
      const L = getSubLayout('acropolis', isOcean);
      const progFlags = computeZoneProgression('acropolis', state).flags;
      const hasWonder = !!techs.ziggurat_blueprint || ws >= 1;
      const hasBank = (b.treasury_bank || 0) > 0;
      const hasMarket = (b.market_plaza || 0) > 0;
      const hasLibrary = (b.scribe_library || 0) > 0;
      const hasTemple = (b.sun_temple || 0) > 0;
      const hasTheatre = (b.amphitheatre || 0) > 0;

      const hovWonder = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'inspect_wonder';
      const hovTax = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'collect_tax';
      const hovMarket = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'visit_market';
      const hovFest = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'hold_festival';

      // 中枢喷泉 / 热泉圣池动态水花与气泡
      drawAcropolisCenterpiece(ctx, L.centerPos[0], L.centerPos[1], t, isOcean, cozyGlow, progFlags.plaza);

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      // 1. 四阶青铜奇观（北部高台 [208, 66]）
      if (hasWonder) {
        pushE(L.wonderPos[1], () => drawBronzeWonder(ctx, L.wonderPos[0], L.wonderPos[1], ws, t, isOcean, cozyGlow, false, hovWonder));
      }
      // 2. 泥板书库 / 潮汐铭典馆（西北侧）
      if (hasLibrary) {
        pushE(L.libraryPos[1], () => drawBronzeLibrarySprite(ctx, L.libraryPos[0], L.libraryPos[1], t, isOcean, cozyGlow, 0.90));
      }
      // 3. 太阳神庙 / 潮汐圣殿（东北高台）
      if (hasTemple) {
        pushE(L.templePos[1], () => drawBronzeTempleSprite(ctx, L.templePos[0], L.templePos[1], t, isOcean, cozyGlow, isFestival, 0.94, hovFest && !hasTheatre));
      }
      // 4. 城邦司库 / 珠贝司库（西石台）
      if (hasBank) {
        pushE(L.bankPos[1], () => drawBronzeBankSprite(ctx, L.bankPos[0], L.bankPos[1], t, isOcean, cozyGlow, sceneSim.taxFlash, 0.92, hovTax));
      }
      // 5. 城邦集市 / 暖流易货广场（东石台）
      if (hasMarket) {
        pushE(L.marketPos[1], () => drawBronzeMarketSprite(ctx, L.marketPos[0], L.marketPos[1], t, isOcean, cozyGlow, sceneSim.marketFlash, 0.92, hovMarket));
      }
      // 6. 露天剧场 / 声波礼堂（南高台）
      if (hasTheatre) {
        pushE(L.theatrePos[1], () => drawBronzeTheatreSprite(ctx, L.theatrePos[0], L.theatrePos[1], t, isOcean, cozyGlow, isFestival, sceneSim.festivalFlash, 0.94, hovFest));
      }
      // 7. 多阶民居（柱廊庭院优先占前排内环 + 夯砖民居补位）
      const hSlots = L.houseSlots;
      const villaN = Math.min(hSlots.length, b.courtyard_villa || 0);
      const houseN = Math.min(hSlots.length - villaN, b.mudbrick_house || 0);
      for (let i = 0; i < villaN; i++) {
        const [hx, hy] = hSlots[i];
        pushE(hy, () => drawBronzeHouseSprite(ctx, hx, hy, true, isOcean, cozyGlow, 0.80));
      }
      for (let i = 0; i < houseN; i++) {
        const [hx, hy] = hSlots[villaN + i];
        pushE(hy, () => drawBronzeHouseSprite(ctx, hx, hy, false, isOcean, cozyGlow, 0.84));
      }

      // 8. 活跃商队沿王庭商街穿行（spr_caravan_cart / spr_ocean_convoy）
      if ((viewData && viewData.tradeCount > 0) || hasMarket) {
        const cv = sceneSim.caravans[1];
        pushE(cv.y + 8, () => drawTradeCaravan(ctx, cv, t, isOcean, 0.96));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'acropolis', villagers, t, viewData, (v) => {
        if (v.role === 'bank') return L.bankPos;
        if (v.role === 'market') return L.marketPos;
        if (v.role === 'library') return L.libraryPos;
        if (v.role === 'theatre') return L.theatrePos;
        return L.centerPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'acropolis');
      drawSubSceneRaiders(ctx, 'acropolis', t, viewData, L.raidPos[0], L.raidPos[1]);

      // 顶层交互标牌
      if (hasWonder) {
        const wName = (profile && profile.wonderName) || (isOcean ? '深海青铜潮汐神殿' : '青铜太阳阶梯塔');
        if (viewData.badgesVisible !== false || hovWonder) {
          drawPixelPill(ctx, L.wonderPos[0], L.wonderPos[1] + 9, `${wName} ${ws}/4`, {
            bg: hovWonder ? '#fef3c7' : (ws >= 4 ? '#fefce8' : '#fffdf5'),
            border: hovWonder ? '#b45309' : (ws >= 4 ? '#ca8a04' : (isOcean ? '#0f766e' : '#92400e')),
            fg: hovWonder ? '#78350f' : (ws >= 4 ? '#854d0e' : '#261e15')
          });
        }
      }
      if (hasBank) {
        drawHotspotCue(ctx, L.bankPos[0], L.bankPos[1] - 12, 22, isOcean ? '巡查珠贝税关' : '巡查司库税关', hovTax, viewData.badgesVisible !== false, isOcean);
      } else {
        drawHotspotCue(ctx, L.centerPos[0], L.centerPos[1], 24, isOcean ? '巡视礁邦中枢' : '巡视城邦王庭', hovTax, viewData.badgesVisible !== false, isOcean);
      }
      if (hasMarket) {
        drawHotspotCue(ctx, L.marketPos[0], L.marketPos[1] - 12, 22, isOcean ? '巡访暖流广场' : '巡访城邦集市', hovMarket, viewData.badgesVisible !== false, isOcean);
      }
      if (hasTheatre) {
        drawHotspotCue(ctx, L.theatrePos[0], L.theatrePos[1] - 12, 22, isOcean ? '深海和鸣庆典' : '举办礼乐庆典', hovFest, viewData.badgesVisible !== false, isOcean);
      } else if (hasTemple) {
        drawHotspotCue(ctx, L.templePos[0], L.templePos[1] - 10, 22, isOcean ? '潮汐祭礼' : '太阳祭礼', hovFest, viewData.badgesVisible !== false, isOcean);
      }

    } else if (zoneId === 'foundry') {
      const L = getSubLayout('foundry', isOcean);
      const hasFoundry = (b.bronze_foundry || 0) > 0;
      const hasKiln = (b.brick_kiln || 0) > 0;
      const hasFurnace = (b.high_furnace || 0) > 0;
      const hasTextile = (b.textile_hall || 0) > 0;
      const boosted = !!(state && state.foundryBoostTimer > 0);

      const hovStoke = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'stoke_foundry';
      const hovBricks = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'pull_bricks';

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      if (hasFurnace) {
        pushE(L.furnacePos[1], () => drawBronzeFurnaceSprite(ctx, L.furnacePos[0], L.furnacePos[1], t, isOcean, cozyGlow, boosted, 0.98, hovStoke));
      }
      if (hasFoundry) {
        pushE(L.foundryPos[1], () => drawBronzeFoundrySprite(ctx, L.foundryPos[0], L.foundryPos[1], t, isOcean, cozyGlow, boosted, sceneSim.foundryFlare, 0.96, hovStoke));
        const ingotCount = Math.min(L.ingotSlots.length, b.bronze_foundry);
        for (let i = 0; i < ingotCount; i++) {
          const [ix, iy] = L.ingotSlots[i];
          pushE(iy, () => drawBuildingSprite(ctx, 'bld_b_prop_ingots', ix, iy, 0.90, { isOcean }));
        }
      }
      if (hasKiln) {
        pushE(L.kilnPos[1], () => drawBronzeKilnSprite(ctx, L.kilnPos[0], L.kilnPos[1], t, isOcean, cozyGlow, sceneSim.kilnFlash, 0.96, hovBricks));
      }
      if (hasTextile) {
        pushE(L.textilePos[1], () => drawBronzeTextileSprite(ctx, L.textilePos[0], L.textilePos[1], t, isOcean, cozyGlow, 0.94));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'foundry', villagers, t, viewData, (v) => {
        if (v.role === 'kiln') return L.kilnPos;
        if (v.role === 'furnace') return L.furnacePos;
        if (v.role === 'textile') return L.textilePos;
        return L.foundryPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawHotspotCue(ctx, L.foundryPos[0], L.foundryPos[1] - 12, 24,
        hasFoundry ? (isOcean ? '裂隙增压铸铜' : '鼓风旺炉铸铜') : (isOcean ? '勘探热泉铸坪' : '整备初铸工坪'),
        hovStoke, viewData.badgesVisible !== false, isOcean);
      drawHotspotCue(ctx, L.kilnPos[0], L.kilnPos[1] - 12, 24,
        hasKiln ? (isOcean ? '出室整玄武砖' : '出窑整备硬砖') : (isOcean ? '采整玄武岩坯' : '整备窑砖石料'),
        hovBricks, viewData.badgesVisible !== false, isOcean);

    } else if (zoneId === 'farmland') {
      const L = BRONZE_LAYOUTS.map_bronze_farmland;
      const activePlots = getFarmlandActivePlots(state);
      const hasGranary = (b.silo_granary || 0) > 0;
      const hasAqueduct = !!techs.stone_aqueduct || (b.irrigated_estate || 0) >= 2;

      drawFarmCanalEffects(ctx, L, t, hasAqueduct || activePlots > 0, (state && state.canalBoostTimer > 0) || hasAqueduct, isOcean);

      for (let i = 0; i < L.cropPlots.length; i++) {
        if (i >= activePlots) continue;
        const plot = L.cropPlots[i];
        const ps = sceneSim.farmPlots[i];
        const isHov = hoveredTarget && hoveredTarget.kind === 'plot' && hoveredTarget.plotIdx === i;
        drawFarmCropPlot(ctx, plot, ps, true, t, viewData);
        if (isHov) {
          ctx.save();
          ctx.strokeStyle = isOcean ? '#5eead4' : '#facc15';
          ctx.lineWidth = 1.5;
          ctx.setLineDash([3, 2]);
          ctx.strokeRect(plot.x + 1, plot.y + 1, plot.w - 2, plot.h - 2);
          ctx.restore();
        }
      }

      const drawables = [];
      const seqRef = { n: 0 };
      const hovGran = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'check_granary';
      if (hasGranary) {
        drawables.push({
          y: L.storagePad.footY,
          order: seqRef.n++,
          draw: () => drawBronzeGranarySprite(ctx, L.storagePad.x, L.storagePad.footY, isOcean, cozyGlow, sceneSim.granaryFlash, 0.98, hovGran)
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
            const drawn = drawEntitySprite(ctx, pestKey, pxX, pyY + Math.sin(t * 8) * 1.5, isOcean ? 20 : 22, isOcean ? 20 : 18, {
              isOcean,
              flipX: Math.sin(t * 2) < 0,
              shadowRx: 10,
              shadowRy: 3,
              shadowYOff: 9
            });
            if (!drawn) {
              drawPixelOvalShadow(ctx, pxX, pyY + 9, 10, 3);
              drawPixelOval(ctx, pxX, pyY, 6, 5, isOcean ? '#581c87' : '#65a30d', isOcean ? '#c084fc' : '#bef264', isOcean ? '#3b0764' : '#365314', '#142614');
            }
          }
        });
      }

      if (activePlots > 0) {
        pushSubVillagersToQueue(drawables, seqRef, ctx, 'farmland', villagers, t, viewData, (v, idx) => {
          const p = L.cropPlots[idx % activePlots];
          return [p.cx, p.cy];
        });
      }

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'farmland');

      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) {
        const plot = L.cropPlots[sceneSim.farmPest.plotIdx % L.cropPlots.length];
        drawPixelPill(ctx, plot.cx, plot.cy - 14, isOcean ? '🟣 清除噬藻海胆' : '🐛 点击除害护庄', { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' });
      }
      if (hasGranary) {
        drawHotspotCue(ctx, L.storagePad.x, L.storagePad.y, 24, isOcean ? '巡检承压保鲜仓' : '粮仓通风护粮', hovGran, viewData.badgesVisible !== false, isOcean);
      }
      const hovSluice = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'tend_canal';
      drawHotspotCue(ctx, L.sluiceGate.x, L.sluiceGate.y, 24, isOcean ? '疏通暖流导渠' : '疏通引水石闸', hovSluice, viewData.badgesVisible !== false, isOcean);

      if (viewData.badgesVisible !== false && activePlots > 0) {
        const pestIdx = (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) ? sceneSim.farmPest.plotIdx : -1;
        let ripeIdx = sceneSim.farmPlots.findIndex((p, idx) => idx < activePlots && p.growth >= 0.85 && idx !== pestIdx);
        if (ripeIdx >= 0) {
          const rp = L.cropPlots[ripeIdx];
          drawPixelPill(ctx, rp.cx, rp.y - 4 + Math.round(Math.sin(t * 4) * 1.5), isOcean ? '✨ 藻庄可收' : '✨ 熟穗可收', {
            bg: '#fefce8', border: '#ca8a04', fg: '#854d0e'
          });
        }
      }

    } else if (zoneId === 'harbor') {
      const L = getSubLayout('harbor', isOcean);
      const hasWharf = (b.harbor_wharf || 0) > 0;
      const hasSpy = (b.spy_guild || 0) > 0;
      const shipCount = ((viewData && viewData.tradeCount > 0) || (b.harbor_wharf || 0) >= 2) ? 2 : 1;

      // 河水/深海洋流微光波纹
      for (let i = 0; i < 8; i++) {
        const wx = 110 + ((i * 39 + Math.floor(t * 14)) % 270);
        const wy = 166 + (i % 4) * 16;
        px(ctx, wx, wy, isOcean ? 'rgba(153, 246, 228, 0.52)' : 'rgba(240, 249, 255, 0.72)', 7, 1);
      }

      const hovWharf = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'unload_cargo';
      const hovShip = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'dispatch_ship';
      const hovSpy = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'meet_spy';

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      if (hasWharf) {
        pushE(L.wharfPos[1], () => drawBronzeWharfSprite(ctx, L.wharfPos[0], L.wharfPos[1], t, isOcean, cozyGlow, sceneSim.wharfFlash, 0.98, hovWharf));
        const crateN = Math.min(L.crateSlots.length, Math.max(1, b.harbor_wharf));
        for (let i = 0; i < crateN; i++) {
          const [cx, cy] = L.crateSlots[i];
          pushE(cy, () => drawBuildingSprite(ctx, 'bld_b_prop_crates', cx, cy, 0.92, { isOcean }));
        }
      }
      if (hasSpy) {
        pushE(L.spyPos[1], () => drawBronzeSpySprite(ctx, L.spyPos[0], L.spyPos[1], t, isOcean, cozyGlow, sceneSim.spyFlash, 0.88, hovSpy));
      }

      for (let i = 0; i < shipCount; i++) {
        const sh = sceneSim.ships[i];
        const isThisHov = hovShip && hoveredTarget.shipIdx === i;
        pushE(sh.y + 8, () => drawMerchantShip(ctx, sh.x, sh.y, t, isOcean, cozyGlow, sh.flipX, 1.0, isThisHov));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'harbor', villagers, t, viewData, (v) => {
        if (v.role === 'spy') return L.spyPos;
        return L.wharfPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'harbor');
      drawSubSceneRaiders(ctx, 'harbor', t, viewData, L.raidPos[0], L.raidPos[1]);

      drawHotspotCue(ctx, L.wharfPos[0], L.wharfPos[1] - 12, 24,
        hasWharf ? (isOcean ? '洋流商栈卸货' : '码头卸货入库') : (isOcean ? '整备洋流泊位' : '整理河湾码头'),
        hovWharf, viewData.badgesVisible !== false, isOcean);
      const leadShip = sceneSim.ships[0];
      if (viewData.badgesVisible !== false || hovShip) {
        drawPixelPill(ctx, leadShip.x, leadShip.y - 22, isOcean ? '🌊 催发洋流商舟' : '⛵ 催发青铜商船', {
          bg: hovShip ? '#fef3c7' : '#f0fdfa', border: hovShip ? '#b45309' : '#0f766e', fg: hovShip ? '#78350f' : '#134e4a'
        });
      }
      if (hasSpy) {
        drawHotspotCue(ctx, L.spyPos[0], L.spyPos[1] - 10, 20, isOcean ? '暗流情报坊' : '接洽密探行会', hovSpy, viewData.badgesVisible !== false, isOcean);
      }

    } else if (zoneId === 'frontier') {
      const L = getSubLayout('frontier', isOcean);
      const hasMine = (b.copper_tin_mine || 0) > 0;
      const hasBarracks = (b.bronze_barracks || 0) > 0;
      const hasWall = (b.city_wall || 0) > 0;
      const hasTin = !!techs.tin_prospecting || hasMine;

      const hovOre = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'mine_ore';
      const hovDrill = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'drill_garrison';
      const hovWall = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'patrol_wall';

      // 1. 孔雀石铜脉 & 银白锡脉矿闪
      for (let i = 0; i < L.copperVein.glints.length; i++) {
        const [gx, gy] = L.copperVein.glints[i];
        if (Math.sin(t * 4.4 + i * 1.7) > 0.15) {
          px(ctx, gx, gy - 2, '#5eead4', 1, 5);
          px(ctx, gx - 2, gy, '#5eead4', 5, 1);
          px(ctx, gx, gy, '#ffffff', 1, 1);
        }
      }
      drawBayerPixelLight(ctx, L.copperVein.x, L.copperVein.y, 24, 'rgba(45, 212, 191, 0.44)', 0.38);

      if (hasTin) {
        for (let i = 0; i < L.tinVein.glints.length; i++) {
          const [gx, gy] = L.tinVein.glints[i];
          if (Math.sin(t * 5.0 + i * 1.5) > 0.15) {
            px(ctx, gx, gy - 2, '#e2e8f0', 1, 5);
            px(ctx, gx - 2, gy, '#e2e8f0', 5, 1);
            px(ctx, gx, gy, '#ffffff', 1, 1);
          }
        }
        drawBayerPixelLight(ctx, L.tinVein.x, L.tinVein.y, 24, 'rgba(226, 232, 240, 0.44)', 0.38);
      }
      if (sceneSim.oreFlash > 0) {
        drawBayerPixelLight(ctx, L.copperVein.x, L.copperVein.y, 26, 'rgba(94, 234, 212, 0.78)', 0.68);
        if (hasTin) drawBayerPixelLight(ctx, L.tinVein.x, L.tinVein.y, 26, 'rgba(226, 232, 240, 0.78)', 0.68);
      }

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      if (hasMine) {
        pushE(L.minePos[1], () => drawBronzeMineSprite(ctx, L.minePos[0], L.minePos[1], t, isOcean, cozyGlow, 0.98, hovOre));
      }
      if (hasBarracks) {
        pushE(L.barracksPos[1], () => drawBronzeBarracksSprite(ctx, L.barracksPos[0], L.barracksPos[1], t, isOcean, cozyGlow, (state && state.drillBoostTimer > 0), sceneSim.drillFlash, 0.98, hovDrill));
      }
      if (hasWall) {
        pushE(L.wallPos[1], () => drawBronzeWallSprite(ctx, L.wallPos[0], L.wallPos[1], t, isOcean, cozyGlow, hasRaidHere, sceneSim.wallFlash, 0.96, hovWall));
        if ((b.city_wall || 0) >= 2 && L.wallPos2) {
          pushE(L.wallPos2[1], () => drawBronzeWallSprite(ctx, L.wallPos2[0], L.wallPos2[1], t, isOcean, cozyGlow, hasRaidHere, sceneSim.wallFlash, 0.90, false));
        }
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'frontier', villagers, t, viewData, (v) => {
        if (v.role === 'tin') return [L.tinVein.x, L.tinVein.y];
        if (v.role === 'copper') return [L.copperVein.x, L.copperVein.y];
        if (v.role === 'wall') return L.wallPos;
        return L.barracksPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawSubSceneRaiders(ctx, 'frontier', t, viewData, L.raidPos[0], L.raidPos[1]);

      drawHotspotCue(ctx, L.copperVein.x, L.copperVein.y + 4, 24, isOcean ? '采热泉铜脉' : '深采孔雀铜脉', hovOre, viewData.badgesVisible !== false, isOcean);
      if (hasTin) {
        drawHotspotCue(ctx, L.tinVein.x, L.tinVein.y + 4, 24, isOcean ? '采海岭锡砂' : '开采银白锡脉', hovOre, viewData.badgesVisible !== false, isOcean);
      }
      if (hasBarracks) {
        drawHotspotCue(ctx, L.barracksPos[0], L.barracksPos[1] - 12, 24, isOcean ? '演武礁甲卫队' : '青铜兵营演武', hovDrill, viewData.badgesVisible !== false, isOcean);
      }
      if (hasWall) {
        drawHotspotCue(ctx, L.wallPos[0], L.wallPos[1] - 12, 22, isOcean ? '巡查玄武礁壁' : '巡查城邦砖墙', hovWall, viewData.badgesVisible !== false, isOcean);
      }
    }
  }

  // =========================================================================
  // 10. 连续四季光影插值、云影/水下焦散、暖冬炉辉与季节环境粒子
  // =========================================================================
  function renderAtmosphere(ctx, dt, t, viewData, zoneId) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const weather = (viewData && viewData.weather) || (DATA && DATA.WEATHERS.sunny) || { id: 'sunny' };
    const sw = computeSeasonWeights(viewData);
    lastSeasonWeights = sw;

    const isStorm = (weather.id === 'rain' || weather.id === 'storm');
    const isSnowWeather = weather.id === 'snow';
    const isColdOcean = isOcean && (isSnowWeather || sw.winter > 0.45);

    if (isOcean) {
      // 水下四季透亮光束与缓缓飘移的焦散光带（绝不漆黑！）
      const beamInt = (isStorm ? 0.11 : 0.16) + sw.summer * 0.14 + sw.spring * 0.06;
      drawBayerSunbeams(ctx, t, beamInt, 'rgba(204, 251, 241, 0.36)');

      // 飘移斜向水下焦散光带
      ctx.save();
      ctx.fillStyle = `rgba(153, 246, 228, ${(0.032 + sw.summer * 0.025).toFixed(3)})`;
      for (let b = 0; b < 3; b++) {
        const bx = ((t * 9 + b * 155) % (WORLD_W + 140)) - 90;
        ctx.beginPath();
        ctx.moveTo(bx, 0);
        ctx.lineTo(bx + 44, 0);
        ctx.lineTo(bx - 16, WORLD_H);
        ctx.lineTo(bx - 60, WORLD_H);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();

      // 细碎海底焦散闪点
      for (let k = 0; k < 20; k++) {
        const cx = ((k * 43 + Math.sin(t * 0.9 + k * 1.7) * 14) % (WORLD_W - 12) + WORLD_W) % (WORLD_W - 12) + 6;
        const cy = ((k * 29 + Math.cos(t * 0.7 + k * 2.3) * 8) % (WORLD_H - 18) + WORLD_H) % (WORLD_H - 18) + 10;
        const shimmer = Math.sin(t * 2.4 + k * 1.9);
        if (shimmer > 0.25) {
          px(ctx, cx, cy, shimmer > 0.72 ? 'rgba(204, 251, 241, 0.54)' : 'rgba(153, 246, 228, 0.36)', shimmer > 0.72 ? 3 : 2, 1);
        }
      }

      // 水下四季柔和滤色
      if (sw.autumn > 0.04) {
        ctx.fillStyle = `rgba(217, 119, 6, ${(0.055 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.04 || isSnowWeather) {
        const wAlpha = Math.max(sw.winter * 0.095, isSnowWeather ? 0.075 : 0);
        ctx.fillStyle = `rgba(56, 189, 248, ${wAlpha.toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
    } else {
      // 陆地缓缓飘移的低透明度流云斜影
      ctx.save();
      ctx.fillStyle = isStorm ? 'rgba(30, 41, 59, 0.072)' : 'rgba(30, 41, 59, 0.040)';
      for (let c = 0; c < 3; c++) {
        const cx = ((t * 7.5 + c * 165) % (WORLD_W + 170)) - 110;
        const cy = 22 + c * 62;
        ctx.beginPath();
        ctx.ellipse(cx, cy, 56, 18, -0.18, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // 盛夏暖金 4×4 Bayer 斜射阳光束
      if (sw.summer > 0.08 && !isStorm) {
        drawBayerSunbeams(ctx, t, sw.summer * 0.23, 'rgba(254, 243, 199, 0.34)');
      }

      // 陆地连续四季明朗天光滤色（春夏明媚、金秋琥珀、凛冬清澈银白日光，绝不发黑！）
      if (sw.spring > 0.04) {
        ctx.fillStyle = `rgba(254, 249, 231, ${(0.038 * sw.spring).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.summer > 0.04) {
        ctx.fillStyle = `rgba(254, 240, 138, ${(0.058 * sw.summer).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.autumn > 0.04) {
        ctx.fillStyle = `rgba(217, 119, 6, ${(0.098 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.04 || isSnowWeather) {
        const wAlpha = Math.max(sw.winter * 0.13, isSnowWeather ? 0.09 : 0);
        ctx.fillStyle = `rgba(186, 214, 240, ${wAlpha.toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
    }

    // 寒冬围炉 & 金秋暖意 4×4 Bayer 焦点暖光（庭院炉窗、铸坊炉火、奇观辉光与热泉光晕）
    if (sw.cozyGlow > 0.15) {
      const g = sw.cozyGlow;
      const b = (lastState && lastState.buildings) || {};
      const ws = Math.max((lastState && lastState.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
      const warmCol = isOcean ? 'rgba(94, 234, 212, 0.44)' : 'rgba(251, 191, 36, 0.46)';
      const goldCol = isOcean ? 'rgba(254, 249, 195, 0.42)' : 'rgba(254, 240, 138, 0.48)';
      const s = 0.22 + g * 0.30;
      if (zoneId === 'overview') {
        drawBayerPixelLight(ctx, 208, 116, Math.round(36 + g * 12), warmCol, s);
        if (ws >= 3) drawBayerPixelLight(ctx, 208, 74, Math.round(22 + g * 8), goldCol, s + 0.05);
        if ((b.bronze_foundry || 0) > 0 || (b.high_furnace || 0) > 0) {
          drawBayerPixelLight(ctx, 98, 58, Math.round(22 + g * 8), isOcean ? 'rgba(45,212,191,0.46)' : 'rgba(249,115,22,0.48)', s + 0.04);
        }
      } else if (zoneId === 'acropolis') {
        const L = getSubLayout('acropolis', isOcean);
        drawBayerPixelLight(ctx, L.centerPos[0], L.centerPos[1] - 4, Math.round(38 + g * 14), warmCol, s);
        if (ws >= 1) drawBayerPixelLight(ctx, L.wonderPos[0], L.wonderPos[1] - 28, Math.round((ws >= 4 ? 38 : 26) + g * 10), goldCol, s + (ws >= 4 ? 0.10 : 0));
        if ((b.treasury_bank || 0) > 0) drawBayerPixelLight(ctx, L.bankPos[0], L.bankPos[1] - 14, 24, warmCol, s);
        if ((b.market_plaza || 0) > 0) drawBayerPixelLight(ctx, L.marketPos[0], L.marketPos[1] - 14, 24, warmCol, s);
        if ((b.sun_temple || 0) > 0) drawBayerPixelLight(ctx, L.templePos[0], L.templePos[1] - 22, 26, goldCol, s);
      } else if (zoneId === 'foundry') {
        const L = getSubLayout('foundry', isOcean);
        const fCol = isOcean ? 'rgba(45, 212, 191, 0.48)' : 'rgba(249, 115, 22, 0.50)';
        if ((b.bronze_foundry || 0) > 0) drawBayerPixelLight(ctx, L.foundryPos[0], L.foundryPos[1] - 14, 34, fCol, s + 0.06);
        if ((b.high_furnace || 0) > 0) drawBayerPixelLight(ctx, L.furnacePos[0], L.furnacePos[1] - 16, 38, goldCol, s + 0.08);
        if ((b.brick_kiln || 0) > 0) drawBayerPixelLight(ctx, L.kilnPos[0], L.kilnPos[1] - 14, 28, fCol, s + 0.04);
      } else if (zoneId === 'harbor') {
        const L = getSubLayout('harbor', isOcean);
        if ((b.harbor_wharf || 0) > 0) drawBayerPixelLight(ctx, L.wharfPos[0], L.wharfPos[1] - 14, 28, warmCol, s);
        if ((b.spy_guild || 0) > 0) drawBayerPixelLight(ctx, L.spyPos[0], L.spyPos[1] - 14, 22, 'rgba(45, 212, 191, 0.48)', s + 0.04);
      } else if (zoneId === 'frontier') {
        const L = getSubLayout('frontier', isOcean);
        if ((b.bronze_barracks || 0) > 0) drawBayerPixelLight(ctx, L.barracksPos[0], L.barracksPos[1] - 16, 26, warmCol, s);
        if ((b.copper_tin_mine || 0) > 0) drawBayerPixelLight(ctx, L.minePos[0], L.minePos[1] - 14, 26, warmCol, s);
        if ((b.city_wall || 0) > 0) drawBayerPixelLight(ctx, L.wallPos[0], L.wallPos[1] - 24, 24, goldCol, s);
      }
    }

    // 主导季节（决定无风暴时的精致季节飘浮粒子）
    const domSeason = (sw.winter >= sw.autumn && sw.winter >= sw.summer && sw.winter >= sw.spring) ? 'winter'
      : ((sw.autumn >= sw.summer && sw.autumn >= sw.spring) ? 'autumn'
        : (sw.summer >= sw.spring ? 'summer' : 'spring'));

    for (let idx = 0; idx < weatherParticles.length; idx++) {
      const p = weatherParticles[idx];
      if (isOcean) {
        if (isStorm && idx % 2 === 0) {
          p.x -= (weather.id === 'storm' ? 92 : 64) * dt;
          p.y += Math.sin(t * 3 + p.phase) * 5 * dt;
          if (p.x < -8) { p.x = WORLD_W + 6; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, 'rgba(165, 243, 252, 0.58)', weather.id === 'storm' ? 6 : 4, 1);
        } else if (isColdOcean && idx % 2 === 0) {
          // 冬季寒流海洋雪
          p.x -= 14 * dt;
          p.y += (8 + Math.sin(t * 1.4 + p.phase) * 4) * dt;
          if (p.x < -4) { p.x = WORLD_W + 4; p.y = Math.random() * WORLD_H; }
          if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(186, 230, 253, 0.78)' : 'rgba(224, 242, 254, 0.68)', p.size, p.size);
        } else if (domSeason === 'spring' && idx % 3 === 0) {
          // 春季暖潮微光浮游微粒
          p.x += Math.sin(t * 1.5 + p.phase) * 7 * dt;
          p.y -= (5 + p.size * 3) * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, idx % 2 === 0 ? 'rgba(110, 231, 183, 0.72)' : 'rgba(94, 234, 212, 0.68)', p.size, 1);
        } else if (domSeason === 'autumn' && idx % 3 === 0) {
          // 秋季琥珀巨藻孢子
          p.x += (6 + Math.sin(t * 1.8 + p.phase) * 6) * dt;
          p.y += (5 + p.size * 2) * dt;
          if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
          if (p.x > WORLD_W) p.x = 0;
          px(ctx, p.x, p.y, idx % 2 === 0 ? 'rgba(253, 230, 138, 0.76)' : 'rgba(94, 234, 212, 0.64)', p.size, 1);
        } else {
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
      } else if (isSnowWeather || domSeason === 'winter') {
        // 寒冬清澈日光下的柔和飘雪
        p.y += (16 + p.size * 4) * dt;
        p.x += Math.sin(t * 1.4 + p.phase) * 9 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, idx % 3 === 0 ? 'rgba(224, 242, 254, 0.85)' : 'rgba(248, 250, 252, 0.90)', p.size, p.size);
      } else if (domSeason === 'autumn') {
        // 金秋飘落枫金秋叶
        if (idx % 2 !== 0) continue;
        p.y += (14 + p.size * 5) * dt;
        p.x += (10 + Math.sin(t * 2.2 + p.phase) * 11) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -2;
        const leafCol = idx % 6 === 0 ? 'rgba(234, 88, 12, 0.84)' : (idx % 4 === 0 ? 'rgba(245, 158, 11, 0.86)' : 'rgba(251, 191, 36, 0.82)');
        px(ctx, p.x, p.y, leafCol, p.size >= 2 ? 2 : 2, 1);
      } else if (domSeason === 'spring') {
        // 暖春随风轻舞的花瓣微光
        if (idx % 2 !== 0) continue;
        p.y += (10 + p.size * 3) * dt;
        p.x += (8 + Math.sin(t * 2.0 + p.phase) * 9) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -2;
        const petalCol = idx % 4 === 0 ? 'rgba(249, 168, 212, 0.82)' : 'rgba(254, 243, 199, 0.84)';
        px(ctx, p.x, p.y, petalCol, 2, 1);
      } else {
        // 盛夏日光浮尘微光
        p.y -= 4.5 * dt;
        p.x += Math.sin(t + p.phase) * 3 * dt;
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
  // 11. 4×4 Bayer 径向像素溶解转场与单区离屏渲染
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
      lastEarlyKey = comp.earlyKey || '';
    }
    targetCtx.imageSmoothingEnabled = false;
    if (comp.source) {
      targetCtx.drawImage(comp.source, 0, 0, WORLD_W, WORLD_H);
    } else {
      targetCtx.fillStyle = profile.isAquatic ? '#0d3b46' : '#8f7d58';
      targetCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    const spriteSet = isActiveRender ? new Set() : null;
    const entitySet = isActiveRender ? new Set() : null;
    activeSpriteTracker = spriteSet;
    activeEntitySpriteTracker = entitySet;
    try {
      if (effectiveZone === 'overview') {
        renderOverview(targetCtx, dt, t, state, viewData);
      } else {
        renderSubScene(targetCtx, effectiveZone, dt, t, state, viewData);
      }
    } finally {
      activeSpriteTracker = null;
      activeEntitySpriteTracker = null;
      if (isActiveRender && spriteSet) {
        lastRenderedBuildingSprites = Array.from(spriteSet).sort();
      }
      if (isActiveRender && entitySet) {
        lastRenderedEntitySprites = Array.from(entitySet).sort();
      }
    }

    updateAndRenderFxParticles(targetCtx, dt, effectiveZone);
    renderAtmosphere(targetCtx, dt, t, viewData, effectiveZone);
  }

  // =========================================================================
  // 12. 命中检测（覆盖全部 18 项 onZoneAction + 5 大区域 + 23 物种小人）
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
        const rz = Z[raid.zone] || Z.acropolis;
        if (Math.hypot(wx - rz.x, wy - (rz.y - 18)) <= 26) {
          return {
            kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
            desc: isOcean ? '直接督战礁甲卫士击退深海袭扰！' : '直接督战青铜甲兵击退来犯敌寇！',
            x: rz.x, y: rz.y - 18
          };
        }
      }
      for (const zid of ['acropolis', 'foundry', 'farmland', 'frontier', 'harbor']) {
        const z = Z[zid];
        const zDef = DATA && DATA.ZONE_BY_ID && DATA.ZONE_BY_ID[zid];
        if (Math.hypot(wx - z.x, wy - z.y) <= (z.r || 38)) {
          if (!isZoneOpen(zid, lastState)) {
            const info = (DATA && DATA.getZoneUnlockInfo)
              ? DATA.getZoneUnlockInfo(zid, profile)
              : { wildLabel: '待开辟区域', unlockHint: '研究对应科技后开辟', lockedToast: '尚未开辟' };
            return {
              kind: 'locked_zone', id: zid,
              label: info.wildLabel,
              desc: info.unlockHint || info.wildHint,
              meta: info.lockedToast,
              x: z.x, y: z.y
            };
          }
          const name = (DATA && DATA.getZoneDisplayName)
            ? DATA.getZoneDisplayName(zid, lastState, profile)
            : ((profile.zoneNames && profile.zoneNames[zid]) || z.label);
          const zHint = (profile.zoneHints && profile.zoneHints[zid])
            || (isOcean && zDef && zDef.oceanHint)
            || (zDef && zDef.hint)
            || z.label;
          return {
            kind: 'zone', id: zid, label: name,
            desc: zHint + '（点击或滚轮放大进入子场景）',
            x: z.x, y: z.y
          };
        }
      }
      return null;
    }

    // 1. 紧急袭扰敌群
    const raid = lastView.raid;
    if (raid && raid.phase === 'active' && raid.zone === activeZone) {
      const L = getSubLayout(activeZone, isOcean);
      const rp = L.raidPos || [216, 154];
      if (Math.hypot(wx - rp[0], wy - rp[1]) <= 34) {
        return {
          kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
          desc: isOcean ? '点击督战痛击深海来敌，守卫礁邦！' : '点击督战痛击来犯之敌，守卫城邦！',
          x: rp[0], y: rp[1]
        };
      }
    }

    // 2. 农田害虫 / 噬藻海胆
    if (activeZone === 'farmland' && sceneSim.farmPest.active) {
      const activePlots = getFarmlandActivePlots(lastState);
      if (sceneSim.farmPest.plotIdx < activePlots) {
        const plot = BRONZE_LAYOUTS.map_bronze_farmland.cropPlots[sceneSim.farmPest.plotIdx % 6];
        if (Math.hypot(wx - plot.cx, wy - plot.cy) <= 22) {
          return {
            kind: 'pest', id: 'clear_pest',
            label: isOcean ? '清除噬藻海胆' : '清除田间害虫',
            desc: isOcean ? '点击立即清理啃食巨藻的海胆，保护藻庄并获额外粮产！' : '点击立即除害护庄，保护收成并获额外粮食！',
            x: plot.cx, y: plot.cy
          };
        }
      }
    }

    // 3. 子场景族人小人互动
    const vList = subVillagers[activeZone] || [];
    for (let i = vList.length - 1; i >= 0; i--) {
      const v = vList[i];
      if (Math.hypot(wx - v.x, wy - v.y) <= 16) {
        const jName = getJobDisplayName(v.job, profile);
        const spName = (lastView.species && lastView.species.name) || '城邦民';
        return {
          kind: 'villager',
          villagerId: v.id,
          villagerRef: v,
          id: 'inspire_villager',
          job: v.job,
          label: `${jName} · ${v.taskText}`,
          desc: `${spName}正在忙碌中。点击鼓舞干劲，立刻收获对应产出！`,
          x: v.x, y: v.y
        };
      }
    }

    // 4. 五大子场景核心建筑与热点
    if (activeZone === 'acropolis') {
      const L = getSubLayout('acropolis', isOcean);
      const ws = Math.max(0, Math.min(4, Number((lastView && lastView.wonderStage != null) ? lastView.wonderStage : (lastState.wonderStage || 0))));
      const hasWonder = !!techs.ziggurat_blueprint || ws >= 1;
      const hasBank = (b.treasury_bank || 0) > 0;
      const hasMarket = (b.market_plaza || 0) > 0;
      const hasTheatre = (b.amphitheatre || 0) > 0;
      const hasTemple = (b.sun_temple || 0) > 0;

      if (hasWonder && Math.hypot(wx - L.wonderPos[0], wy - (L.wonderPos[1] - 20)) <= 34) {
        const wName = profile.wonderName || (isOcean ? '深海青铜潮汐神殿' : '青铜太阳阶梯塔');
        return {
          kind: 'action', id: 'inspect_wonder',
          tag: '时代奇观',
          meta: ws >= 4 ? '奇观已竣工 · 点击瞻仰并查看面板' : '点击跳转奇观工程面板推进建造',
          label: `${wName}（${ws}/4 阶）`,
          desc: ws >= 4
            ? (isOcean ? '宏伟的深海青铜潮汐神殿璀璨落成，照耀整座礁邦迈向铁器黎明！' : '巍峨的青铜太阳阶梯塔耸立苍穹，照耀整座城邦迈向铁器黎明！')
            : (isOcean ? '宏伟深海青铜奇观正在高台稳步崛起。点击查看建造进度。' : '青铜时代奇观正在北侧高台稳步崛起。点击查看建造进度。'),
          x: L.wonderPos[0], y: L.wonderPos[1] - 18
        };
      }
      if (hasBank && Math.hypot(wx - L.bankPos[0], wy - (L.bankPos[1] - 16)) <= 28) {
        return {
          kind: 'action', id: 'collect_tax',
          tag: isOcean ? '珠贝司库' : '国库税关',
          label: isOcean ? '巡查珠贝司库' : '巡查城邦司库',
          desc: isOcean ? '核验珠贝国库与商税账册，立即征收一笔珠贝税收！' : '核验国库金殿与商税账册，立即征收一笔金币税收！',
          x: L.bankPos[0], y: L.bankPos[1] - 14
        };
      }
      if (hasMarket && Math.hypot(wx - L.marketPos[0], wy - (L.marketPos[1] - 16)) <= 28) {
        return {
          kind: 'action', id: 'visit_market',
          tag: isOcean ? '暖流广场' : '城邦集市',
          meta: '点击打开政商外交集市面板',
          label: isOcean ? '巡访暖流易货广场' : '巡访城邦集市',
          desc: isOcean ? '八方商旅汇聚的深海易货广场，点击快速打开集市买卖调剂物资。' : '车马云集的青铜城邦集市，点击快速打开集市买卖调剂物资。',
          x: L.marketPos[0], y: L.marketPos[1] - 14
        };
      }
      if (hasTheatre && Math.hypot(wx - L.theatrePos[0], wy - (L.theatrePos[1] - 16)) <= 30) {
        return {
          kind: 'action', id: 'hold_festival',
          tag: isOcean ? '声波礼堂' : '城邦礼乐',
          label: isOcean ? '举办深海和鸣庆典' : '举办城邦礼乐庆典',
          desc: isOcean ? '奏响深海声波史诗，提振全礁邦士气 +16% 或切磋铭典！' : '在露天剧场举办盛大庆典，提振全邦士气 +16% 或切磋典籍！',
          x: L.theatrePos[0], y: L.theatrePos[1] - 14
        };
      }
      if (hasTemple && Math.hypot(wx - L.templePos[0], wy - (L.templePos[1] - 18)) <= 28) {
        return {
          kind: 'action', id: 'hold_festival',
          tag: isOcean ? '潮汐圣殿' : '太阳神庙',
          label: isOcean ? '主持潮汐圣殿祭礼' : '主持太阳神庙祭礼',
          desc: isOcean ? '在潮汐圣殿举行盛大祭礼，振奋全礁邦士气与灵感！' : '在太阳神庙举行礼祭，振奋全城邦士气与典籍灵感！',
          x: L.templePos[0], y: L.templePos[1] - 16
        };
      }
      if (Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 32) {
        return {
          kind: 'action', id: 'collect_tax',
          label: isOcean ? '巡视礁邦中枢' : '巡视王庭广场',
          desc: isOcean ? '巡查礁邦核心与账目，立即收获珠贝或藻贝补给！' : '巡查城邦王庭核心，立即征收金币或收集口粮补给！',
          x: L.centerPos[0], y: L.centerPos[1]
        };
      }
    } else if (activeZone === 'foundry') {
      const L = getSubLayout('foundry', isOcean);
      const hasFurnace = (b.high_furnace || 0) > 0;
      if (hasFurnace && Math.hypot(wx - L.furnacePos[0], wy - (L.furnacePos[1] - 18)) <= 30) {
        return {
          kind: 'action', id: 'stoke_foundry',
          label: isOcean ? '超压熔炉增压' : '双风箱高温鼓风',
          desc: isOcean ? '加压热泉熔炉 25 秒产率 +30%，并直接压铸青铜锭或补采铜锡！' : '全力鼓风高温炉 25 秒产率 +30%，并直接铸造青铜锭或补采矿料！',
          x: L.furnacePos[0], y: L.furnacePos[1] - 16
        };
      }
      if (Math.hypot(wx - L.foundryPos[0], wy - (L.foundryPos[1] - 14)) <= 32) {
        return {
          kind: 'action', id: 'stoke_foundry',
          label: isOcean ? '裂隙增压铸铜' : '鼓风旺炉铸铜',
          desc: isOcean ? '25 秒内铸室提速 +30%，原料充足时立刻铸出 1 块深海青铜锭！' : '25 秒内铸坊提速 +30%，原料充足时立刻铸出 1 块青铜锭！',
          x: L.foundryPos[0], y: L.foundryPos[1] - 14
        };
      }
      if (Math.hypot(wx - L.kilnPos[0], wy - (L.kilnPos[1] - 14)) <= 32) {
        return {
          kind: 'action', id: 'pull_bricks',
          label: isOcean ? '出室整玄武砖' : '出窑整备硬砖',
          desc: isOcean ? '原料充足时立刻压制 1 块凝结玄武砖，否则补采一批玄武礁石！' : '原料充足时立刻烧制 1 块硬砖，否则补采一批优质石料！',
          x: L.kilnPos[0], y: L.kilnPos[1] - 14
        };
      }
    } else if (activeZone === 'farmland') {
      const L = BRONZE_LAYOUTS.map_bronze_farmland;
      const hasGranary = (b.silo_granary || 0) > 0;
      if (hasGranary && Math.hypot(wx - L.storagePad.x, wy - L.storagePad.y) <= L.storagePad.r) {
        return {
          kind: 'action', id: 'check_granary',
          label: isOcean ? '巡检承压保鲜仓' : '巡检砖砌粮仓',
          desc: isOcean ? '疏通冷流保鲜仓：40 秒内腐败减半并抢救余粮！' : '通风翻晒大粮仓：40 秒内腐败减半并抢救余粮！',
          x: L.storagePad.x, y: L.storagePad.y
        };
      }
      if (Math.hypot(wx - L.sluiceGate.x, wy - L.sluiceGate.y) <= L.sluiceGate.r) {
        return {
          kind: 'action', id: 'tend_canal',
          label: isOcean ? '疏通暖流导渠' : '疏通引水石闸',
          desc: isOcean ? '开启暖流导渠：25 秒内藻庄产率 +25% 并加快生长！' : '开闸引水润田：25 秒内良田产率 +25% 并加快成熟！',
          x: L.sluiceGate.x, y: L.sluiceGate.y
        };
      }
      const activePlots = getFarmlandActivePlots(lastState);
      for (let i = 0; i < activePlots && i < L.cropPlots.length; i++) {
        const p = L.cropPlots[i];
        if (wx >= p.x && wx <= p.x + p.w && wy >= p.y && wy <= p.y + p.h) {
          const ps = sceneSim.farmPlots[i];
          const ripe = ps.growth >= 0.85;
          return {
            kind: 'plot', plotIdx: i, ripe, id: 'harvest_crop',
            label: ripe
              ? (isOcean ? '藻庄熟收' : '抢收金黄熟穗')
              : (isOcean ? `藻庄 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）` : `良田 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）`),
            desc: ripe
              ? (isOcean ? '巨藻与贝类已饱满成熟！点击立即采收丰厚藻贝粮产。' : '金黄谷穗已饱满成熟！点击立即收割丰厚粮食。')
              : (isOcean ? '藻庄正在茁壮生长，点击也可提前采收少量藻贝。' : '庄园作物茁壮生长中，点击也可提前收割少量粮食。'),
            x: p.cx, y: p.cy
          };
        }
      }
    } else if (activeZone === 'harbor') {
      const L = getSubLayout('harbor', isOcean);
      const shipCount = ((lastView && lastView.tradeCount > 0) || (b.harbor_wharf || 0) >= 2) ? 2 : 1;
      for (let i = 0; i < shipCount; i++) {
        const sh = sceneSim.ships[i];
        if (Math.hypot(wx - sh.x, wy - (sh.y - 4)) <= 26) {
          return {
            kind: 'action', id: 'dispatch_ship', shipIdx: i,
            label: isOcean ? '催发洋流商舟' : '催发青铜商船',
            desc: isOcean ? '顺流催发深海货运商舟，立刻结算一笔洋流商贸珠贝收益！' : '扬帆催发远航青铜商船，立刻结算一笔商路金币收益！',
            x: sh.x, y: sh.y - 4
          };
        }
      }
      if ((b.spy_guild || 0) > 0 && Math.hypot(wx - L.spyPos[0], wy - (L.spyPos[1] - 14)) <= 26) {
        return {
          kind: 'action', id: 'meet_spy',
          tag: isOcean ? '暗流情报' : '外交密探',
          label: isOcean ? '接洽暗流探子' : '接洽密探行会',
          desc: isOcean ? '翻阅周边礁邦暗流密报并收获潮汐铭典，同时定位外交面板！' : '查阅周边城邦密报并收获典籍知识，同时定位外交面板！',
          x: L.spyPos[0], y: L.spyPos[1] - 14
        };
      }
      if (Math.hypot(wx - L.wharfPos[0], wy - (L.wharfPos[1] - 14)) <= 32 ||
          ((b.harbor_wharf || 0) > 0 && Math.hypot(wx - L.crateSlots[0][0], wy - L.crateSlots[0][1]) <= 26)) {
        return {
          kind: 'action', id: 'unload_cargo',
          label: isOcean ? '洋流商栈卸货' : '商栈码头卸货',
          desc: isOcean ? '指挥装卸洋流商舟货箱，立刻入库巨藻韧木与珠贝收益！' : '指挥装卸码头商船货箱，立刻入库木材与金币收益！',
          x: L.wharfPos[0], y: L.wharfPos[1] - 12
        };
      }
    } else if (activeZone === 'frontier') {
      const L = getSubLayout('frontier', isOcean);
      const hasMine = (b.copper_tin_mine || 0) > 0;
      const hasBarracks = (b.bronze_barracks || 0) > 0;
      const hasWall = (b.city_wall || 0) > 0;
      const hasTin = !!techs.tin_prospecting || hasMine;

      if (Math.hypot(wx - L.copperVein.x, wy - L.copperVein.y) <= L.copperVein.r) {
        return {
          kind: 'action', id: 'mine_ore',
          label: isOcean ? '开采热泉铜脉' : '深采孔雀铜脉',
          desc: isOcean ? '撬采海底热泉铜矿与伴生锡砂！' : '挥镐开采闪耀的孔雀石铜矿与伴生锡矿！',
          x: L.copperVein.x, y: L.copperVein.y
        };
      }
      if (hasTin && Math.hypot(wx - L.tinVein.x, wy - L.tinVein.y) <= L.tinVein.r) {
        return {
          kind: 'action', id: 'mine_ore',
          label: isOcean ? '采掘海岭锡砂' : '开采银白锡脉',
          desc: isOcean ? '沿裂谷岩缝采掘稀有海岭锡砂与铜矿！' : '沿悬崖裂隙采掘青铜关键原料锡矿与铜矿！',
          x: L.tinVein.x, y: L.tinVein.y
        };
      }
      if (hasMine && Math.hypot(wx - L.minePos[0], wy - (L.minePos[1] - 16)) <= 30) {
        return {
          kind: 'action', id: 'mine_ore',
          label: isOcean ? '热泉铜锡矿井' : '铜锡矿井坑口',
          desc: isOcean ? '巡检矿口并运出刚采掘的热泉铜锡矿砂！' : '巡检矿井并运出刚采掘的铜矿与锡矿！',
          x: L.minePos[0], y: L.minePos[1] - 16
        };
      }
      if (hasBarracks && Math.hypot(wx - L.barracksPos[0], wy - (L.barracksPos[1] - 16)) <= 30) {
        return {
          kind: 'action', id: 'drill_garrison',
          label: isOcean ? '演武礁甲军营' : '青铜兵营演武',
          desc: isOcean ? '检阅操练深海礁甲阵列：30 秒内全军战力 +15%！' : '检阅演练青铜矛盾军阵：30 秒内全军战力 +15%！',
          x: L.barracksPos[0], y: L.barracksPos[1] - 16
        };
      }
      if (hasWall && Math.hypot(wx - L.wallPos[0], wy - (L.wallPos[1] - 18)) <= 30) {
        return {
          kind: 'action', id: 'patrol_wall',
          label: isOcean ? '巡查玄武礁壁' : '巡查城邦砖墙',
          desc: isOcean ? '巡防海岭玄武礁壁，遇袭可助战、平时补采玄武礁石！' : '巡视加固城邦砖墙与箭楼，遇袭可助战、平时补采石料！',
          x: L.wallPos[0], y: L.wallPos[1] - 18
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
    const prevZ = ovLayout.zones[activeZone] || ovLayout.zones.acropolis;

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
      spawnFxBurst('farmland', hit.x, hit.y, isOcean ? ['#5eead4', '#a78bfa', '#ccfbf1'] : ['#86efac', '#fef08a', '#fb7185'], 9);
      if (callbacks.onZoneAction) callbacks.onZoneAction('farmland', 'clear_pest', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'plot') {
      const ps = sceneSim.farmPlots[hit.plotIdx];
      ps.harvestFlash = 0.35;
      if (hit.ripe) ps.growth = 0.14;
      else ps.growth = Math.max(0.1, ps.growth - 0.15);
      spawnFxBurst('farmland', hit.x, hit.y,
        isOcean ? ['#5eead4', '#ccfbf1', '#84cc16'] : ['#facc15', '#fef08a', '#4ade80'],
        hit.ripe ? 10 : 6);
      if (callbacks.onZoneAction) callbacks.onZoneAction('farmland', 'harvest_crop', { plotId: ps.id, ripe: !!hit.ripe, x: hit.x, y: hit.y });
      return;
    }

    // 专属动作光效与粒子反馈
    if (hit.id === 'inspect_wonder') {
      sceneSim.wonderPulse = 1.2;
      spawnRipple('acropolis', hit.x, hit.y + 8, isOcean ? '#5eead4' : '#fef08a');
      spawnFxBurst('acropolis', hit.x, hit.y - 4, isOcean ? ['#5eead4', '#bae6fd', '#ffffff'] : ['#fef08a', '#fbbf24', '#ffffff'], 12, { shape: 'star', vyBias: -24, grav: 6 });
    } else if (hit.id === 'collect_tax') {
      sceneSim.taxFlash = 0.55;
      spawnFxBurst('acropolis', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#fef9c3', '#ffffff'] : ['#fde047', '#f59e0b', '#ffffff'], 9, { shape: 'star', vyBias: -20, grav: 12 });
    } else if (hit.id === 'visit_market') {
      sceneSim.marketFlash = 0.55;
      spawnFxBurst('acropolis', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#e0f2fe', '#fef08a'] : ['#fef08a', '#f59e0b', '#ffffff'], 8, { shape: 'star', vyBias: -18, grav: 12 });
    } else if (hit.id === 'hold_festival') {
      sceneSim.festivalFlash = 0.85;
      spawnRipple('acropolis', hit.x, hit.y + 6, isOcean ? '#5eead4' : '#fde047');
      spawnFxBurst('acropolis', hit.x, hit.y - 8, isOcean ? ['#5eead4', '#ccfbf1', '#fef9c3'] : ['#fde047', '#fb923c', '#ffffff'], 12, { shape: 'star', vyBias: -24, grav: 8 });
    } else if (hit.id === 'stoke_foundry') {
      sceneSim.foundryFlare = 0.9;
      spawnFxBurst('foundry', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#fef9c3', '#ccfbf1'] : ['#fef08a', '#fb923c', '#ef4444'], 12, { vyBias: -26, grav: isOcean ? -6 : 24 });
    } else if (hit.id === 'pull_bricks') {
      sceneSim.kilnFlash = 0.55;
      spawnFxBurst('foundry', hit.x, hit.y - 4, isOcean ? ['#94a3b8', '#5eead4', '#ffffff'] : ['#fdba74', '#c2410c', '#fef08a'], 9, { vyBias: -20 });
    } else if (hit.id === 'tend_canal') {
      sceneSim.canalSplash = 0.65;
      spawnFxBurst('farmland', hit.x, hit.y, ['#38bdf8', '#bae6fd', '#ffffff'], 11, { vyBias: -20 });
      spawnRipple('farmland', hit.x - 10, hit.y, '#e0f2fe');
    } else if (hit.id === 'check_granary') {
      sceneSim.granaryFlash = 0.45;
      spawnFxBurst('farmland', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#e0f2fe', '#ffffff'] : ['#fef08a', '#facc15', '#ffffff'], 8, { shape: 'star', vyBias: -16, grav: 12 });
    } else if (hit.id === 'unload_cargo') {
      sceneSim.wharfFlash = 0.55;
      spawnFxBurst('harbor', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#fef9c3'] : ['#fde68a', '#d97706'], 9, { vyBias: -18 });
    } else if (hit.id === 'dispatch_ship') {
      const sh = sceneSim.ships[hit.shipIdx || 0];
      if (sh) { sh.pause = 0; sh.boost = 3.5; }
      spawnRipple('harbor', hit.x, hit.y + 4, isOcean ? '#5eead4' : '#e0f2fe');
      spawnFxBurst('harbor', hit.x, hit.y - 4, ['#fde047', '#fef9c3', '#ffffff'], 10, { shape: 'star', vyBias: -20, grav: 10 });
    } else if (hit.id === 'meet_spy') {
      sceneSim.spyFlash = 0.65;
      spawnFxBurst('harbor', hit.x, hit.y - 6, ['#5eead4', '#ccfbf1', '#fef9c3'], 8, { shape: 'star', vyBias: -18, grav: 8 });
    } else if (hit.id === 'mine_ore') {
      sceneSim.oreFlash = 0.45;
      spawnFxBurst('frontier', hit.x, hit.y, ['#2dd4bf', '#e2e8f0', '#fef08a'], 10);
    } else if (hit.id === 'drill_garrison') {
      sceneSim.drillFlash = 0.65;
      spawnFxBurst('frontier', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#fecdd3', '#ffffff'] : ['#fb7185', '#fde047', '#ffffff'], 10, { shape: 'star', vyBias: -20 });
    } else if (hit.id === 'patrol_wall') {
      sceneSim.wallFlash = 0.55;
      spawnFxBurst('frontier', hit.x, hit.y - 8, isOcean ? ['#5eead4', '#94a3b8'] : ['#e7e5e4', '#fde047'], 8);
    }

    if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, hit.id, { x: hit.x, y: hit.y });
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
          zone: '海域入口', locked_zone: '待开辟海域', raid: '紧急防卫', villager: '族人互动',
          pest: '清除藻害', plot: '潮汐藻庄', action: '礁邦交互'
        } : {
          zone: '城邦区入口', locked_zone: '待开辟区域', raid: '紧急防卫', villager: '族人互动',
          pest: '田间除害', plot: '灌溉良田', action: '城邦交互'
        };
        callbacks.onHoverChange({
          title: hit.label,
          tag: hit.tag || tagMap[hit.kind] || '场景交互',
          desc: hit.desc,
          meta: hit.kind === 'locked_zone'
            ? (hit.meta || hit.desc)
            : (hit.meta || (hit.kind === 'zone' ? '点击切入精细子场景 · 滚轮缩放' : '左键点击立即互动收获'))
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
      oceanName: z.oceanName,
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
      } else if (activeZone === 'overview' && zoneId && DATA && DATA.ZONE_BY_ID && DATA.ZONE_BY_ID[zoneId]) {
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
    if (kind === 'pest' || (zoneId === 'farmland' && !kind)) {
      sceneSim.farmPest.active = true;
      sceneSim.farmPest.plotIdx = 0;
      sceneSim.farmPest.timer = 30;
    } else if (kind === 'ripe') {
      for (const p of sceneSim.farmPlots) p.growth = 1.0;
    } else if (kind === 'ship' || zoneId === 'harbor') {
      sceneSim.ships[0].u = 0.48;
      sceneSim.ships[0].pause = 4.0;
    } else if (kind === 'ore' || zoneId === 'frontier') {
      sceneSim.oreFlash = 1.2;
    }
    return true;
  }

  function getDebugInfo() {
    const activePlots = getFarmlandActivePlots(lastState);
    const progression = getProgressionState(lastState);
    return {
      stub: false,
      activeZone,
      navMode: nav.mode,
      bgKey: lastBgKey,
      bgDedicated: lastBgDedicated,
      bgComposited: lastBgComposited,
      earlyKey: lastEarlyKey,
      wildKey: lastEarlyKey,
      seasonWeights: { ...lastSeasonWeights },
      renderedBuildingSprites: lastRenderedBuildingSprites.slice(),
      renderedEntitySprites: lastRenderedEntitySprites.slice(),
      renderedSprites: Array.from(new Set([...lastRenderedBuildingSprites, ...lastRenderedEntitySprites])).sort(),
      cam: { ...cam },
      overviewVillagerCount: overviewVillagers.length,
      overviewVillagerRoutes: overviewVillagers.map(v => v.routeZone),
      subVillagerCounts: Object.fromEntries(Object.entries(subVillagers).map(([k, v]) => [k, v.length])),
      farmActivePlots: activePlots,
      farmRipeCount: sceneSim.farmPlots.slice(0, activePlots).filter(p => p.growth >= 0.85).length,
      dynamics: {
        farmPest: sceneSim.farmPest.active,
        shipPos: [Math.round(sceneSim.ships[0].x), Math.round(sceneSim.ships[0].y)],
        caravanPos: [Math.round(sceneSim.caravans[0].x), Math.round(sceneSim.caravans[0].y)]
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
    if (!displayCanvas) return;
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

  window.STARFIRE_BRONZE_SCENE = {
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
    resetProgressionTracker,
    getProgressionState,
    getDebugInfo,
    BRONZE_LAYOUTS
  };
})();
