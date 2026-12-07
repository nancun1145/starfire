// 星火 · 第 3 时代（铁器时代 · 帝国与机械黎明）416×234 2.5D 像素视窗引擎
// 包含：
//  - 全部 24 张铁器地图（12 建成 + 12 张 1:1 对齐 _early 底图）与缓存 4×4 Bayer 渐进合成器
//  - 全部 32 张手绘铁器像素建筑/奇观/机械货堆精灵（零程序方块建筑 + 严格 OCEAN_SAFE_SPRITES 守卫）
//  - 3 画布平移缩放 + 4×4 Bayer 径向像素溶解转场 SceneNav
//  - 23 物种真实精灵小人动画（陆行/飞行/游动/固着根系菌丝 + 10 大铁器岗位工具与粒子）
//  - 动态帝国铁首商船/深海重钢潜水货艇、四阶星仪灯塔(旋转4×4 Bayer光束)/裂谷钢骨穹顶奇观、五子场景全交互热点
//
// 接口契约（完全兼容 iron_age.js）：
//   window.STARFIRE_IRON_SCENE = {
//     init, render, resize, enterZone, exitToOverview, getActiveZone, getZoneList,
//     spawnInteractiveHint, spawnInteractive, triggerZoneReveal,
//     resetProgressionTracker, getProgressionState, getDebugInfo, IRON_LAYOUTS
//   }
(function () {
  'use strict';

  const WORLD_W = 416;
  const WORLD_H = 234;
  const DATA = window.STARFIRE_IRON_DATA;

  // 4×4 Bayer 有序抖动矩阵（归一化 0..15/16，严格用于像素点光源、灯塔光束、水下光柱与渐进/溶解遮罩）
  const BAYER4 = [
    [ 0 / 16,  8 / 16,  2 / 16, 10 / 16],
    [12 / 16,  4 / 16, 14 / 16,  6 / 16],
    [ 3 / 16, 11 / 16,  1 / 16,  9 / 16],
    [15 / 16,  7 / 16, 13 / 16,  5 / 16]
  ];

  // =========================================================================
  // 1. 精确多区布局表 IRON_LAYOUTS（全部 12 张陆/海铁器地图逐像素核验坐标）
  // =========================================================================
  const IRON_LAYOUTS = {
    map_iron_overview_land: {
      key: 'map_iron_overview_land',
      view: 'land',
      size: [416, 234],
      centerPos: [208, 118],
      zones: {
        capital: {
          id: 'capital', label: '帝国王都', x: 208, y: 114, r: 44,
          badge: [208, 152], focus: [208, 114, 1.8],
          wonderPos: [208, 82],
          mintPos: [254, 98],
          boilerPos: [160, 98],
          printingPos: [256, 136],
          hospitalPos: [162, 136],
          houseSlots: [
            [178, 108], [238, 108], [182, 140], [234, 140],
            [144, 120], [272, 120]
          ]
        },
        steelworks: {
          id: 'steelworks', label: '钢铁工区', x: 98, y: 66, r: 40,
          badge: [98, 96], focus: [98, 66, 1.8],
          furnacePos: [102, 60],
          ironMinePos: [64, 52],
          coalMinePos: [138, 52],
          cementPos: [70, 80],
          glassPos: [134, 78],
          steelPos: [102, 82]
        },
        estate: {
          id: 'estate', label: '水车庄园', x: 96, y: 168, r: 40,
          badge: [96, 198], focus: [96, 168, 1.8],
          siloPos: [44, 154],
          watermillPos: [148, 180],
          fieldBounds: [26, 142, 154, 214]
        },
        academy: {
          id: 'academy', label: '帝国学院', x: 344, y: 58, r: 40,
          badge: [344, 88], focus: [344, 58, 1.8],
          academyPos: [354, 48],
          observatoryPos: [388, 56],
          printingPos: [318, 54],
          gearsPos: [352, 66]
        },
        citadel: {
          id: 'citadel', label: '铁壁要塞', x: 320, y: 170, r: 40,
          badge: [320, 198], focus: [320, 170, 1.8],
          fortressPos: [364, 142],
          portPos: [312, 178],
          hospitalPos: [274, 166],
          shipPath: [[408, 154], [362, 182], [326, 208], [274, 224]]
        }
      },
      roads: {
        steelworks: [[208, 118], [166, 98],  [132, 78],  [98, 66]],
        estate:     [[208, 118], [174, 136], [140, 154], [98, 168]],
        academy:    [[208, 118], [254, 100], [296, 80],  [340, 62]],
        citadel:    [[208, 118], [248, 138], [284, 154], [312, 174]]
      }
    },

    map_iron_overview_ocean: {
      key: 'map_iron_overview_ocean',
      view: 'underwater',
      size: [416, 234],
      centerPos: [208, 116],
      ventPos: [208, 116],
      zones: {
        capital: {
          id: 'capital', label: '裂谷帝都', x: 208, y: 114, r: 44,
          badge: [208, 152], focus: [208, 114, 1.8],
          wonderPos: [208, 82],
          mintPos: [256, 98],
          boilerPos: [160, 98],
          printingPos: [254, 136],
          hospitalPos: [162, 136],
          houseSlots: [
            [178, 108], [238, 108], [182, 140], [234, 140],
            [144, 120], [272, 120]
          ]
        },
        steelworks: {
          id: 'steelworks', label: '裂谷熔铸区', x: 98, y: 66, r: 40,
          badge: [98, 96], focus: [98, 66, 1.8],
          furnacePos: [100, 60],
          ironMinePos: [64, 52],
          coalMinePos: [134, 54],
          cementPos: [70, 80],
          glassPos: [132, 78],
          steelPos: [102, 82]
        },
        estate: {
          id: 'estate', label: '潮汐藻园', x: 96, y: 168, r: 40,
          badge: [96, 198], focus: [96, 168, 1.8],
          siloPos: [42, 152],
          watermillPos: [148, 180],
          fieldBounds: [22, 142, 156, 214]
        },
        academy: {
          id: 'academy', label: '深海博物院', x: 328, y: 62, r: 40,
          badge: [328, 92], focus: [328, 62, 1.8],
          academyPos: [326, 66],
          observatoryPos: [364, 58],
          printingPos: [290, 58],
          gearsPos: [326, 80]
        },
        citadel: {
          id: 'citadel', label: '深海钢堡', x: 320, y: 170, r: 40,
          badge: [320, 198], focus: [320, 170, 1.8],
          fortressPos: [366, 146],
          portPos: [314, 174],
          hospitalPos: [274, 166],
          shipPath: [[406, 150], [366, 182], [328, 210], [278, 224]]
        }
      },
      roads: {
        steelworks: [[208, 116], [166, 98],  [132, 80],  [100, 66]],
        estate:     [[208, 116], [174, 136], [138, 156], [98, 168]],
        academy:    [[208, 116], [250, 98],  [288, 80],  [326, 64]],
        citadel:    [[208, 116], [248, 138], [284, 156], [312, 174]]
      }
    },

    map_iron_capital: {
      key: 'map_iron_capital',
      view: 'land',
      size: [416, 234],
      centerPos: [208, 120],
      wonderPos: [208, 60],
      mintPos: [337, 70],
      boilerPos: [84, 128],
      printingPos: [332, 138],
      hospitalPos: [208, 212],
      houseSlots: [
        [142, 94], [274, 94], [140, 168], [276, 164],
        [76, 70], [374, 110]
      ],
      guardPatrol: [[336, 184], [304, 194], [278, 206], [358, 206]],
      raidPos: [334, 184]
    },

    map_iron_capital_ocean: {
      key: 'map_iron_capital_ocean',
      view: 'underwater',
      size: [416, 234],
      centerPos: [208, 120],
      wonderPos: [208, 62],
      mintPos: [339, 68],
      boilerPos: [104, 124],
      printingPos: [314, 132],
      hospitalPos: [208, 206],
      houseSlots: [
        [142, 88], [274, 88], [142, 168], [274, 168],
        [70, 82], [368, 134]
      ],
      guardPatrol: [[334, 184], [302, 196], [276, 206], [356, 204]],
      raidPos: [334, 184]
    },

    map_iron_steelworks: {
      key: 'map_iron_steelworks',
      view: 'land',
      size: [416, 234],
      ironVein: { x: 102, y: 56, r: 30, glints: [[68, 62], [96, 54], [122, 46], [138, 40]] },
      coalVein: { x: 230, y: 52, r: 32, glints: [[194, 58], [224, 50], [254, 42], [276, 32]] },
      ironMinePos: [64, 90],
      coalMinePos: [292, 90],
      // 5 个手绘工业石台基座精确中心
      cementPos: [112, 134],
      furnacePos: [210, 144],
      glassPos: [316, 134],
      boilerPos: [143, 184],
      steelPropPos: [143, 184],
      steelPropAltPos: [210, 186],
      gearsPropPos: [296, 182],
      raidPos: [210, 166],
      workerZone: [130, 138, 286, 174]
    },

    map_iron_steelworks_ocean: {
      key: 'map_iron_steelworks_ocean',
      view: 'underwater',
      size: [416, 234],
      ironVein: { x: 82, y: 52, r: 30, glints: [[52, 58], [78, 50], [102, 42], [116, 36]] },
      coalVein: { x: 222, y: 48, r: 32, glints: [[188, 52], [216, 46], [244, 40], [262, 34]] },
      ironMinePos: [66, 90],
      coalMinePos: [292, 90],
      // 5 个手绘圆形钢台基座精确中心
      cementPos: [112, 138],
      furnacePos: [210, 146],
      glassPos: [314, 138],
      boilerPos: [142, 186],
      steelPropPos: [142, 186],
      steelPropAltPos: [214, 186],
      gearsPropPos: [296, 186],
      raidPos: [210, 168],
      workerZone: [132, 140, 284, 176]
    },

    map_iron_academy: {
      key: 'map_iron_academy',
      view: 'land',
      size: [416, 234],
      centerPos: [208, 122],
      // 陆地帝国学院四座大理石露台（北主台、东北八角观星台、西印书台、东仪枢台）
      academyPos: [208, 60],
      observatoryPos: [336, 70],
      printingPos: [84, 130],
      gearsPos: [332, 134],
      studyCourtPos: [118, 172],
      workerZone: [132, 96, 284, 168]
    },

    map_iron_academy_ocean: {
      key: 'map_iron_academy_ocean',
      view: 'underwater',
      size: [416, 234],
      centerPos: [208, 130],
      // 深海博物院四座声学圆形圆盘露台（精确对应 [114,96], [306,88], [118,170], [302,168]）
      academyPos: [114, 108],
      observatoryPos: [306, 104],
      printingPos: [118, 178],
      gearsPos: [302, 178],
      studyCourtPos: [208, 130],
      workerZone: [146, 108, 272, 162]
    },

    map_iron_estate: {
      key: 'map_iron_estate',
      view: 'land',
      size: [416, 234],
      siloPad: { id: 'check_silo', x: 103, y: 61, footY: 76, r: 30, steps: [102, 96] },
      millPad: { id: 'toggle_mill_wheel', x: 354, y: 115, footY: 126, r: 30 },
      cropPlots: [
        { id: 'plot_1', row: 0, col: 0, x: 153, y: 43,  w: 50, h: 52, cx: 178, cy: 69 },
        { id: 'plot_2', row: 0, col: 1, x: 207, y: 43,  w: 50, h: 52, cx: 232, cy: 69 },
        { id: 'plot_3', row: 0, col: 2, x: 261, y: 43,  w: 50, h: 52, cx: 286, cy: 69 },
        { id: 'plot_4', row: 1, col: 0, x: 62,  y: 132, w: 80, h: 58, cx: 102, cy: 161 },
        { id: 'plot_5', row: 1, col: 1, x: 146, y: 132, w: 78, h: 58, cx: 185, cy: 161 },
        { id: 'plot_6', row: 1, col: 2, x: 228, y: 132, w: 82, h: 58, cx: 269, cy: 161 }
      ],
      canalPath: [[316, 0], [340, 32], [358, 66], [356, 115], [352, 152], [332, 190], [282, 234]],
      workerZone: [64, 104, 316, 126]
    },

    map_iron_estate_ocean: {
      key: 'map_iron_estate_ocean',
      view: 'underwater',
      size: [416, 234],
      siloPad: { id: 'check_silo', x: 101, y: 61, footY: 76, r: 30, steps: [101, 96] },
      millPad: { id: 'toggle_mill_wheel', x: 354, y: 114, footY: 128, r: 30 },
      cropPlots: [
        { id: 'plot_1', row: 0, col: 0, x: 153, y: 43,  w: 50, h: 52, cx: 178, cy: 69 },
        { id: 'plot_2', row: 0, col: 1, x: 207, y: 43,  w: 50, h: 52, cx: 232, cy: 69 },
        { id: 'plot_3', row: 0, col: 2, x: 261, y: 43,  w: 50, h: 52, cx: 286, cy: 69 },
        { id: 'plot_4', row: 1, col: 0, x: 62,  y: 132, w: 80, h: 58, cx: 102, cy: 161 },
        { id: 'plot_5', row: 1, col: 1, x: 146, y: 132, w: 78, h: 58, cx: 185, cy: 161 },
        { id: 'plot_6', row: 1, col: 2, x: 228, y: 132, w: 82, h: 58, cx: 269, cy: 161 }
      ],
      canalPath: [[316, 0], [340, 32], [358, 66], [356, 114], [352, 152], [332, 190], [282, 234]],
      workerZone: [64, 104, 316, 126]
    },

    map_iron_citadel: {
      key: 'map_iron_citadel',
      view: 'land',
      size: [416, 234],
      fortressPos: [106, 62],
      portPos: [138, 158],
      hospitalPos: [224, 118],
      provincePos: [364, 186],
      dockPoint: [122, 196],
      shipPath: [[18, 184], [78, 204], [148, 208], [218, 218], [248, 224]],
      raidPos: [262, 138],
      workerZone: [174, 86, 286, 146]
    },

    map_iron_citadel_ocean: {
      key: 'map_iron_citadel_ocean',
      view: 'underwater',
      size: [416, 234],
      fortressPos: [108, 68],
      portPos: [130, 144],
      hospitalPos: [284, 92],
      provincePos: [364, 186],
      dockPoint: [146, 194],
      shipPath: [[20, 184], [88, 198], [156, 202], [220, 216], [254, 224]],
      raidPos: [262, 136],
      workerZone: [172, 92, 288, 144]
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
  let activeSpriteTracker = null;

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
    farmPlots: IRON_LAYOUTS.map_iron_estate.cropPlots.map((p, idx) => ({
      id: p.id,
      growth: [0.95, 0.80, 0.92, 0.96, 0.72, 0.58][idx % 6],
      harvestFlash: 0
    })),
    farmPest: { active: false, plotIdx: 0, timer: 0, cooldown: 16 },
    millFlash: 0,
    siloFlash: 0,
    wonderPulse: 0,
    mintFlash: 0,
    pressFlash: 0,
    furnaceFlare: 0,
    cementFlash: 0,
    oreFlash: 0,
    obsFlash: 0,
    academyFlash: 0,
    drillFlash: 0,
    portFlash: 0,
    provinceFlash: 0,
    raidHitFlash: 0,
    ships: [
      { u: 0.38, dir: 1, pause: 0, boost: 0, seed: 0.4, x: 148, y: 208, flipX: false },
      { u: 0.78, dir: -1, pause: 0, boost: 0, seed: 2.3, x: 214, y: 218, flipX: true }
    ],
    convoys: [
      { route: 'citadel', u: 0.25, dir: 1, speed: 0.085, seed: 0.6 },
      { route: 'steelworks', u: 0.70, dir: -1, speed: 0.072, seed: 2.1 },
      { route: 'citadel_sub', u: 0.40, dir: 1, speed: 0.095, seed: 1.4 }
    ],
    wildlife: [
      { x: 64, y: 34, vx: 13, baseY: 34, amp: 5, freq: 1.4, seed: 0.3, kind: 'bird' },
      { x: 254, y: 26, vx: -11, baseY: 26, amp: 4, freq: 1.7, seed: 2.1, kind: 'bird' },
      { x: 88, y: 54, vx: 10, baseY: 54, amp: 6, freq: 1.2, seed: 0.8, kind: 'fish' },
      { x: 310, y: 122, vx: -9, baseY: 122, amp: 7, freq: 1.0, seed: 2.6, kind: 'fish' },
      { x: 174, y: 84, vx: 4.5, baseY: 84, amp: 9, freq: 0.85, seed: 1.5, kind: 'jelly' },
      { x: 346, y: 66, vx: -4.0, baseY: 66, amp: 8, freq: 0.92, seed: 3.4, kind: 'jelly' }
    ]
  };

  const overviewVillagers = [];
  const subVillagers = { capital: [], steelworks: [], academy: [], estate: [], citadel: [] };
  let villagerIdSeq = 1;

  // =========================================================================
  // 3. 基础工具、平滑连续四季权重、布局获取与地图加载
  // =========================================================================
  function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }
  function easeInCubic(t) { return t * t * t; }
  function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }
  function easeInOutQuad(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

  // 连续 C¹ 余弦四季权重（0..1 春 / 1..2 夏 / 2..3 秋 / 3..4 冬），严格杜绝生硬切黑！
  function computeSeasonWeights(viewData) {
    let sp = 0.5;
    if (viewData && Number.isFinite(Number(viewData.seasonProgress))) {
      sp = (((Number(viewData.seasonProgress) % 4) + 4) % 4);
    } else if (viewData && viewData.season) {
      const map = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      sp = map[viewData.season.id] !== undefined ? map[viewData.season.id] : 0.5;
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
    // 暖窗与灯火辉度随深秋渐亮，隆冬达到璀璨明灯（冬日始终保持明朗清冷日光！）
    const lanternGlow = clamp01(winter * 1.0 + autumn * 0.30);
    return { progress: sp, spring, summer, autumn, winter, lanternGlow };
  }

  function isZoneOpen(zoneId, state) {
    if (DATA && DATA.isZoneUnlocked) return DATA.isZoneUnlocked(zoneId, state);
    if (!zoneId || zoneId === 'overview' || zoneId === 'capital' || zoneId === 'steelworks') return true;
    const techs = (state && state.techs) || {};
    if (zoneId === 'estate') return !!techs.iron_plough;
    if (zoneId === 'citadel') return !!techs.iron_infantry;
    if (zoneId === 'academy') return !!techs.imperial_academy;
    return false;
  }

  function getEstateActivePlots(state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    if (!techs.iron_plough) return 0;
    return Math.min(6, Math.max(1, 1 + (b.mechanized_farm || 0)));
  }

  function getIntegratedProvinceCount(state, viewData) {
    const provs = (viewData && viewData.provinces) || (state && state.provinces) || {};
    let n = 0;
    for (const k of ['north_iron', 'east_trade', 'south_granary']) {
      if (provs[k] && provs[k].status && provs[k].status !== 'independent') n++;
    }
    return n;
  }

  function isAcademyPowered(state, viewData) {
    const prod = (viewData && typeof viewData.powerProd === 'number') ? viewData.powerProd : 0;
    const en = state && state.power && state.power.enabled;
    if (prod <= 0) return false;
    if (en && en.academy === false) return false;
    // academy is 4th priority (needs mines 2 + cement 2 + craft 2 + academy 3, depending on enabled)
    let demand = 0;
    const mods = (DATA && DATA.POWER_MODULES) || [
      { id: 'mines', mw: 2 }, { id: 'cement', mw: 2 }, { id: 'craft', mw: 2 }, { id: 'academy', mw: 3 }
    ];
    for (const pm of mods) {
      if (en && !en[pm.id]) continue;
      demand += pm.mw;
      if (pm.id === 'academy') return prod >= demand;
    }
    return prod >= 3;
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
      ? IRON_LAYOUTS.map_iron_overview_ocean
      : IRON_LAYOUTS.map_iron_overview_land;
  }

  function getSubLayout(zoneId, isOcean) {
    if (zoneId === 'capital') return isOcean ? IRON_LAYOUTS.map_iron_capital_ocean : IRON_LAYOUTS.map_iron_capital;
    if (zoneId === 'steelworks') return isOcean ? IRON_LAYOUTS.map_iron_steelworks_ocean : IRON_LAYOUTS.map_iron_steelworks;
    if (zoneId === 'academy') return isOcean ? IRON_LAYOUTS.map_iron_academy_ocean : IRON_LAYOUTS.map_iron_academy;
    if (zoneId === 'estate') return isOcean ? IRON_LAYOUTS.map_iron_estate_ocean : IRON_LAYOUTS.map_iron_estate;
    if (zoneId === 'citadel') return isOcean ? IRON_LAYOUTS.map_iron_citadel_ocean : IRON_LAYOUTS.map_iron_citadel;
    return IRON_LAYOUTS.map_iron_capital;
  }

  function resolveMapImage(zoneId, profile) {
    const isOcean = !!(profile && profile.isAquatic);
    let dedicatedKeys = [];
    let fallbackKeys = [];

    if (zoneId === 'overview') {
      dedicatedKeys = isOcean ? ['map_iron_overview_ocean'] : ['map_iron_overview_land'];
      fallbackKeys = isOcean ? ['map_ocean_den', 'map_ord_cephalopod_reef'] : ['map_ceno_grassland'];
    } else if (zoneId === 'capital') {
      dedicatedKeys = isOcean ? ['map_iron_capital_ocean'] : ['map_iron_capital'];
      fallbackKeys = isOcean ? ['map_iron_overview_ocean', 'map_ocean_den'] : ['map_iron_overview_land', 'map_ceno_grassland'];
    } else if (zoneId === 'steelworks') {
      dedicatedKeys = isOcean ? ['map_iron_steelworks_ocean'] : ['map_iron_steelworks'];
      fallbackKeys = isOcean ? ['map_iron_overview_ocean', 'map_ep1_hadean'] : ['map_iron_overview_land', 'map_perm_basin'];
    } else if (zoneId === 'academy') {
      dedicatedKeys = isOcean ? ['map_iron_academy_ocean'] : ['map_iron_academy'];
      fallbackKeys = isOcean ? ['map_iron_overview_ocean', 'map_ord_cephalopod_reef'] : ['map_iron_overview_land', 'map_ceno_grassland'];
    } else if (zoneId === 'estate') {
      dedicatedKeys = isOcean ? ['map_iron_estate_ocean'] : ['map_iron_estate'];
      fallbackKeys = isOcean ? ['map_iron_overview_ocean', 'map_kelp_forest'] : ['map_iron_overview_land', 'map_early_land'];
    } else if (zoneId === 'citadel') {
      dedicatedKeys = isOcean ? ['map_iron_citadel_ocean'] : ['map_iron_citadel'];
      fallbackKeys = isOcean ? ['map_iron_overview_ocean', 'map_ord_cephalopod_reef'] : ['map_iron_overview_land', 'map_ceno_coast'];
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
  // 3B. 4×4 Bayer 渐进地图合成器（*_early 底图 -> 随科技/建筑渐进揭示建成石钢设施）
  // =========================================================================
  function computeZoneProgression(zoneId, state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    const ws = (state && state.wonderStage) || 0;

    if (zoneId === 'overview') {
      const flags = {
        capital: (b.stone_townhouse || 0) >= 3 || (b.grand_insula || 0) > 0 || (b.imperial_mint || 0) > 0 ||
          (b.printing_hall || 0) > 0 || (b.steam_boiler || 0) > 0 || (b.field_hospital || 0) > 0 ||
          !!techs.imperial_roads || !!techs.mint_reform || !!techs.lighthouse_blueprint || ws > 0,
        steelworks: (b.iron_mine || 0) > 0 || (b.coal_mine || 0) > 0 || (b.blast_furnace || 0) > 0 ||
          (b.cement_mill || 0) > 0 || (b.glass_foundry || 0) > 0 || (b.steam_boiler || 0) > 0 || !!techs.bloomery_iron,
        estate: isZoneOpen('estate', state),
        citadel: isZoneOpen('citadel', state),
        academy: isZoneOpen('academy', state)
      };
      return {
        flags,
        sig: `cp:${flags.capital ? 1 : 0}|sw:${flags.steelworks ? 1 : 0}|es:${flags.estate ? 1 : 0}|ct:${flags.citadel ? 1 : 0}|ac:${flags.academy ? 1 : 0}`
      };
    }
    if (zoneId === 'capital') {
      const flags = {
        plaza: (b.stone_townhouse || 0) >= 3 || (b.grand_insula || 0) > 0 || (b.imperial_mint || 0) > 0 ||
          !!techs.imperial_roads || !!techs.mint_reform || !!techs.iron_rebar,
        wonderPad: !!techs.lighthouse_blueprint || ws >= 1,
        mintPad: (b.imperial_mint || 0) > 0 || !!techs.mint_reform,
        westPad: (b.steam_boiler || 0) > 0 || !!techs.high_pressure_boiler || (b.grand_insula || 0) > 0,
        eastPad: (b.printing_hall || 0) > 0 || !!techs.academic_journals || (b.imperial_mint || 0) >= 2,
        southPad: (b.field_hospital || 0) > 0 || !!techs.field_medicine || (b.grand_insula || 0) >= 2
      };
      return {
        flags,
        sig: `pl:${flags.plaza ? 1 : 0}|wp:${flags.wonderPad ? 1 : 0}|mp:${flags.mintPad ? 1 : 0}|w:${flags.westPad ? 1 : 0}|e:${flags.eastPad ? 1 : 0}|s:${flags.southPad ? 1 : 0}`
      };
    }
    if (zoneId === 'steelworks') {
      const flags = {
        veins: (b.iron_mine || 0) > 0 || (b.coal_mine || 0) > 0 || !!techs.bloomery_iron || !!techs.coal_prospecting,
        yard: (b.blast_furnace || 0) > 0 || !!techs.blast_furnace_tech,
        cementPad: (b.cement_mill || 0) > 0 || !!techs.pozzolan_cement,
        glassPad: (b.glass_foundry || 0) > 0 || !!techs.glass_blowing,
        boilerPad: (b.steam_boiler || 0) > 0 || !!techs.high_pressure_boiler || !!techs.steel_carburizing || (b.blast_furnace || 0) >= 2
      };
      return {
        flags,
        sig: `v:${flags.veins ? 1 : 0}|y:${flags.yard ? 1 : 0}|c:${flags.cementPad ? 1 : 0}|g:${flags.glassPad ? 1 : 0}|b:${flags.boilerPad ? 1 : 0}`
      };
    }
    if (zoneId === 'academy') {
      const flags = {
        terrace: (b.grand_academy || 0) > 0 || !!techs.imperial_academy,
        obsPad: (b.observatory || 0) > 0 || !!techs.optical_lenses,
        printPad: (b.printing_hall || 0) > 0 || !!techs.academic_journals,
        gearPad: !!techs.grand_astrolabe || !!techs.mechanical_clock || (b.observatory || 0) >= 2 || (b.grand_academy || 0) >= 2
      };
      return {
        flags,
        sig: `t:${flags.terrace ? 1 : 0}|o:${flags.obsPad ? 1 : 0}|p:${flags.printPad ? 1 : 0}|g:${flags.gearPad ? 1 : 0}`
      };
    }
    if (zoneId === 'estate') {
      const flags = {
        plots: getEstateActivePlots(state),
        silo: (b.iron_silo || 0) > 0,
        watermill: (b.watermill_estate || 0) > 0 || !!techs.waterwheel_drive
      };
      return {
        flags,
        sig: `p:${flags.plots}|s:${flags.silo ? 1 : 0}|w:${flags.watermill ? 1 : 0}`
      };
    }
    if (zoneId === 'citadel') {
      const flags = {
        fortress: (b.iron_fortress || 0) > 0 || !!techs.iron_infantry,
        port: (b.grand_port || 0) > 0 || !!techs.grand_harbor_tech,
        road: !!techs.provincial_governor || !!techs.rail_canal_grid || (b.field_hospital || 0) > 0 || getIntegratedProvinceCount(state) > 0
      };
      return {
        flags,
        sig: `f:${flags.fortress ? 1 : 0}|p:${flags.port ? 1 : 0}|r:${flags.road ? 1 : 0}`
      };
    }
    return { flags: {}, sig: '' };
  }

  function getProgressionState(state) {
    const st = state || lastState || {};
    const unlockedZones = {
      capital: isZoneOpen('capital', st),
      steelworks: isZoneOpen('steelworks', st),
      estate: isZoneOpen('estate', st),
      citadel: isZoneOpen('citadel', st),
      academy: isZoneOpen('academy', st)
    };
    const zones = {};
    for (const zid of ['overview', 'capital', 'steelworks', 'academy', 'estate', 'citadel']) {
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

  function evalProgressiveMaskSdf(zoneId, x, y, flags, isOcean) {
    let d = 9999;
    if (zoneId === 'overview') {
      if (flags.capital) {
        d = Math.min(d,
          sdEllipse(x, y, 208, 118, 72, 42),
          sdCapsule(x, y, 208, 0, 208, 92, 16),
          sdCapsule(x, y, 0, 118, 148, 118, 13),
          sdCapsule(x, y, 268, 118, 416, 118, 13)
        );
      }
      if (flags.steelworks) {
        d = Math.min(d,
          sdRoundRect(x, y, 4, 2, 184, 104, 14),
          sdCapsule(x, y, 126, 76, 174, 102, 18)
        );
      }
      if (flags.estate) {
        d = Math.min(d,
          sdRoundRect(x, y, 2, 124, 188, 232, 14),
          sdCapsule(x, y, 134, 154, 178, 132, 18)
        );
      }
      if (flags.academy) {
        d = Math.min(d,
          sdRoundRect(x, y, 248, 0, 416, 104, 12),
          sdCapsule(x, y, 244, 100, 304, 72, 18)
        );
      }
      if (flags.citadel) {
        d = Math.min(d,
          sdRoundRect(x, y, 248, 126, 416, 234, 14),
          sdCapsule(x, y, 242, 134, 312, 176, 20)
        );
      }
    } else if (zoneId === 'capital') {
      if (flags.plaza) {
        d = Math.min(d,
          sdEllipse(x, y, 208, 122, 96, 64),
          sdCapsule(x, y, 260, 152, 416, 234, 30)
        );
      }
      if (flags.wonderPad) {
        d = Math.min(d, sdRoundRect(x, y, 136, 2, 280, 82, 10));
      }
      if (flags.mintPad) {
        d = Math.min(d, sdEllipse(x, y, 338, 56, 54, 40));
      }
      if (flags.westPad) {
        d = Math.min(d, sdRoundRect(x, y, 32, 64, 144, 154, 12));
      }
      if (flags.eastPad) {
        d = Math.min(d, sdRoundRect(x, y, 274, 82, 378, 160, 12));
      }
      if (flags.southPad) {
        d = Math.min(d, sdRoundRect(x, y, 132, 162, 284, 234, 12));
      }
    } else if (zoneId === 'steelworks') {
      if (flags.veins) {
        d = Math.min(d,
          sdRoundRect(x, y, 22, 14, 396, 98, 10)
        );
      }
      if (flags.yard) {
        d = Math.min(d,
          sdRoundRect(x, y, 148, 90, 274, 162, 10),
          sdRoundRect(x, y, 18, 92, 398, 118, 8)
        );
      }
      if (flags.cementPad) {
        d = Math.min(d, sdRoundRect(x, y, 14, 92, 166, 162, 10));
      }
      if (flags.glassPad) {
        d = Math.min(d, sdRoundRect(x, y, 256, 92, 404, 162, 10));
      }
      if (flags.boilerPad) {
        d = Math.min(d, sdRoundRect(x, y, 14, 146, 404, 224, 12));
      }
    } else if (zoneId === 'academy') {
      if (isOcean) {
        if (flags.terrace) {
          d = Math.min(d,
            sdEllipse(x, y, 208, 130, 88, 66),
            sdEllipse(x, y, 114, 98, 68, 54)
          );
        }
        if (flags.obsPad) {
          d = Math.min(d, sdEllipse(x, y, 304, 96, 72, 54));
        }
        if (flags.printPad) {
          d = Math.min(d, sdEllipse(x, y, 118, 166, 72, 54));
        }
        if (flags.gearPad) {
          d = Math.min(d, sdEllipse(x, y, 300, 166, 72, 54));
        }
      } else {
        if (flags.terrace) {
          d = Math.min(d,
            sdRoundRect(x, y, 136, 4, 282, 82, 10),
            sdEllipse(x, y, 208, 126, 96, 68),
            sdRoundRect(x, y, 152, 170, 264, 234, 8)
          );
        }
        if (flags.obsPad) {
          d = Math.min(d, sdEllipse(x, y, 336, 56, 54, 40));
        }
        if (flags.printPad) {
          d = Math.min(d, sdRoundRect(x, y, 34, 68, 174, 204, 12));
        }
        if (flags.gearPad) {
          d = Math.min(d, sdRoundRect(x, y, 248, 84, 384, 204, 12));
        }
      }
    } else if (zoneId === 'estate') {
      const plots = IRON_LAYOUTS.map_iron_estate.cropPlots;
      const activeN = flags.plots || 0;
      let maxCorridorX = 0;
      for (let i = 0; i < activeN && i < plots.length; i++) {
        const p = plots[i];
        d = Math.min(d, sdRoundRect(x, y, p.x - 8, p.y - 8, p.x + p.w + 8, p.y + p.h + 8, 6));
        if (p.x + p.w + 6 > maxCorridorX) maxCorridorX = p.x + p.w + 6;
      }
      if (activeN > 0) {
        const corrEnd = flags.watermill ? 336 : Math.max(210, maxCorridorX);
        d = Math.min(d, sdRoundRect(x, y, 0, 106, corrEnd, 124, 4));
      }
      if (flags.silo) {
        d = Math.min(d,
          sdRoundRect(x, y, 48, 26, 152, 106, 14),
          sdRoundRect(x, y, 8, 6, 158, 106, 10),
          sdRoundRect(x, y, 8, 118, 52, 224, 10),
          sdRoundRect(x, y, 12, 196, 152, 228, 8)
        );
      }
      if (flags.watermill) {
        d = Math.min(d,
          sdRoundRect(x, y, 314, 80, 404, 152, 12),
          sdCapsule(x, y, 326, 8, 358, 92, 18),
          sdCapsule(x, y, 356, 136, 286, 230, 18)
        );
      }
    } else if (zoneId === 'citadel') {
      if (flags.fortress) {
        d = Math.min(d,
          sdRoundRect(x, y, 28, 2, 198, 96, 12)
        );
      }
      if (flags.port) {
        d = Math.min(d,
          sdRoundRect(x, y, 12, 74, 272, 196, 14),
          sdCapsule(x, y, 160, 136, 98, 188, 28)
        );
      }
      if (flags.road) {
        d = Math.min(d,
          sdRoundRect(x, y, 220, 0, 416, 234, 14),
          sdCapsule(x, y, 200, 124, 364, 186, 36)
        );
      }
    }
    return d;
  }

  function composeProgressiveMap(entry, zoneId, builtU32, earlyU32, prog, isOcean) {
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
          const d = evalProgressiveMaskSdf(zoneId, x, y, flags, isOcean);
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
      ? ['#38bdf8', '#67e8f9', '#fef9c3', '#2dd4bf']
      : ['#fde047', '#fef9c3', '#93c5fd', '#fb923c'];
    spawnRipple(zoneId, cx, cy, isOcean ? '#67e8f9' : '#fef08a');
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
      if (!prev.capital && cur.capital) spawnBayerRevealSparkles('overview', ovLayout.zones.capital.x, ovLayout.zones.capital.y, isOcean);
      if (!prev.steelworks && cur.steelworks) spawnBayerRevealSparkles('overview', ovLayout.zones.steelworks.x, ovLayout.zones.steelworks.y, isOcean);
      if (!prev.estate && cur.estate) spawnBayerRevealSparkles('overview', ovLayout.zones.estate.x, ovLayout.zones.estate.y, isOcean);
      if (!prev.citadel && cur.citadel) spawnBayerRevealSparkles('overview', ovLayout.zones.citadel.x, ovLayout.zones.citadel.y, isOcean);
      if (!prev.academy && cur.academy) spawnBayerRevealSparkles('overview', ovLayout.zones.academy.x, ovLayout.zones.academy.y, isOcean);
    } else if (zoneId === 'capital') {
      const L = getSubLayout('capital', isOcean);
      if (!prev.plaza && cur.plaza) spawnBayerRevealSparkles('capital', L.centerPos[0], L.centerPos[1], isOcean);
      if (!prev.wonderPad && cur.wonderPad) spawnBayerRevealSparkles('capital', L.wonderPos[0], L.wonderPos[1], isOcean);
      if (!prev.mintPad && cur.mintPad) spawnBayerRevealSparkles('capital', L.mintPos[0], L.mintPos[1], isOcean);
      if (!prev.westPad && cur.westPad) spawnBayerRevealSparkles('capital', L.boilerPos[0], L.boilerPos[1], isOcean);
      if (!prev.eastPad && cur.eastPad) spawnBayerRevealSparkles('capital', L.printingPos[0], L.printingPos[1], isOcean);
      if (!prev.southPad && cur.southPad) spawnBayerRevealSparkles('capital', L.hospitalPos[0], L.hospitalPos[1], isOcean);
    } else if (zoneId === 'steelworks') {
      const L = getSubLayout('steelworks', isOcean);
      if (!prev.veins && cur.veins) {
        spawnBayerRevealSparkles('steelworks', L.ironVein.x, L.ironVein.y, isOcean);
        spawnBayerRevealSparkles('steelworks', L.coalVein.x, L.coalVein.y, isOcean);
      }
      if (!prev.yard && cur.yard) spawnBayerRevealSparkles('steelworks', L.furnacePos[0], L.furnacePos[1], isOcean);
      if (!prev.cementPad && cur.cementPad) spawnBayerRevealSparkles('steelworks', L.cementPos[0], L.cementPos[1], isOcean);
      if (!prev.glassPad && cur.glassPad) spawnBayerRevealSparkles('steelworks', L.glassPos[0], L.glassPos[1], isOcean);
      if (!prev.boilerPad && cur.boilerPad) spawnBayerRevealSparkles('steelworks', L.boilerPos[0], L.boilerPos[1], isOcean);
    } else if (zoneId === 'academy') {
      const L = getSubLayout('academy', isOcean);
      if (!prev.terrace && cur.terrace) spawnBayerRevealSparkles('academy', L.academyPos[0], L.academyPos[1], isOcean);
      if (!prev.obsPad && cur.obsPad) spawnBayerRevealSparkles('academy', L.observatoryPos[0], L.observatoryPos[1], isOcean);
      if (!prev.printPad && cur.printPad) spawnBayerRevealSparkles('academy', L.printingPos[0], L.printingPos[1], isOcean);
      if (!prev.gearPad && cur.gearPad) spawnBayerRevealSparkles('academy', L.gearsPos[0], L.gearsPos[1], isOcean);
    } else if (zoneId === 'estate') {
      const L = getSubLayout('estate', isOcean);
      if ((cur.plots || 0) > (prev.plots || 0)) {
        for (let i = (prev.plots || 0); i < cur.plots && i < L.cropPlots.length; i++) {
          spawnBayerRevealSparkles('estate', L.cropPlots[i].cx, L.cropPlots[i].cy, isOcean);
        }
      }
      if (!prev.silo && cur.silo) spawnBayerRevealSparkles('estate', L.siloPad.x, L.siloPad.y, isOcean);
      if (!prev.watermill && cur.watermill) spawnBayerRevealSparkles('estate', L.millPad.x, L.millPad.y, isOcean);
    } else if (zoneId === 'citadel') {
      const L = getSubLayout('citadel', isOcean);
      if (!prev.fortress && cur.fortress) spawnBayerRevealSparkles('citadel', L.fortressPos[0], L.fortressPos[1], isOcean);
      if (!prev.port && cur.port) spawnBayerRevealSparkles('citadel', L.portPos[0], L.portPos[1], isOcean);
      if (!prev.road && cur.road) spawnBayerRevealSparkles('citadel', L.provincePos[0], L.provincePos[1], isOcean);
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

    const isOcean = !!(profile && profile.isAquatic);
    const prog = computeZoneProgression(zoneId, state);
    const builtUrl = bg.img._manifestUrl || bg.img.src || '';
    const earlyUrl = earlyImg._manifestUrl || earlyImg.src || '';
    const fullSig = `${bg.key}@${builtUrl}|${earlyKey}@${earlyUrl}|oc:${isOcean ? 1 : 0}|${prog.sig}`;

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
      composeProgressiveMap(entry, zoneId, builtU32, earlyU32, prog, isOcean);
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
  // 4. 像素美术基元、Bayer 点光源、旋转灯塔光束与粒子系统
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
        const hiW = Math.max(1, Math.round(span * 1.1));
        ctx.fillStyle = hi;
        ctx.fillRect(ix - span + 1, iy + dy, hiW, 1);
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

  // 4×4 Bayer 旋转灯塔/深海声呐光柱（双向扫射，严格使用 BAYER4 矩阵无平滑渐变！）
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
        const rFade = 1 - along / len;
        const aFade = 1 - perp / coneHalf;
        const val = rFade * aFade * strength;
        if (val > bRow[x & 3] + 0.06) {
          ctx.fillRect(x, y, 1, 1);
        }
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
    const bx = Math.max(2, Math.min(WORLD_W - bw - 2, Math.round(cx - bw / 2)));
    const by = Math.max(2, Math.min(WORLD_H - bh - 2, Math.round(cy - bh / 2)));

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

  // =========================================================================
  // 5. 全部铁器手绘像素精灵库（严格 OCEAN_SAFE_SPRITES 守卫！）
  // =========================================================================
  const OCEAN_SAFE_SPRITES = new Set([
    'bld_i_ocean_house', 'bld_i_ocean_insula', 'bld_i_ocean_turbine',
    'bld_i_ocean_silo', 'bld_i_ocean_furnace', 'bld_i_ocean_academy',
    'bld_i_ocean_observatory', 'bld_i_ocean_port', 'bld_i_ocean_fortress',
    'bld_i_ocean_boiler',
    'bld_i_prop_steel', 'bld_i_prop_gears',
    'bld_i_wonder_ocean_s1', 'bld_i_wonder_ocean_s2',
    'spr_iron_sub_freighter', 'spr_ocean_convoy', 'spr_raider_ocean',
    'spr_pest_urchin', 'spr_jelly_glow', 'spr_reef_fish'
  ]);

  const PRELOAD_SPRITE_KEYS = [
    'spr_iron_carrack', 'spr_iron_sub_freighter',
    'spr_caravan_cart', 'spr_ocean_convoy',
    'spr_raider_land', 'spr_raider_ocean',
    'spr_pest_locust', 'spr_pest_urchin',
    'spr_bird_flock', 'spr_reef_fish', 'spr_jelly_glow'
  ];

  // 通用安全精灵绘制（严格执行 OCEAN_SAFE_SPRITES 水下纯净守卫 + 自动登记至 activeSpriteTracker）
  function drawTrackedSprite(ctx, key, cx, cy, w, h, opts = {}) {
    if (!key) return false;
    if (opts.isOcean && !OCEAN_SAFE_SPRITES.has(key)) return false;
    const img = getImageByKey(key);
    if (!isImgReady(img)) return false;
    if (activeSpriteTracker && opts.track !== false) {
      activeSpriteTracker.add(key);
    }
    const dw = Math.max(4, Math.round(w || img.naturalWidth));
    const dh = Math.max(4, Math.round(h || img.naturalHeight));
    if (opts.shadow) {
      drawPixelOvalShadow(ctx, cx, cy + Math.round(dh * 0.44 + (opts.shadowYOff || 0)),
        Math.max(4, Math.round(dw * (opts.shadowRxRatio || 0.36))),
        Math.max(2, Math.round(dh * (opts.shadowRyRatio || 0.14))));
    }
    drawCrispSpritePx(ctx, img, cx, cy, dw, dh, !!opts.flipX, opts.alpha !== undefined ? opts.alpha : 1, opts.scaleX || 1, opts.scaleY || 1);
    return true;
  }

  const BLD_SPRITE_META = {
    // Land (16)
    bld_i_house:             { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.72 },
    bld_i_insula:            { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.68 },
    bld_i_watermill:         { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.34, doorOffY: 0.72 },
    bld_i_silo:              { footInsetRatio: 0.04, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.78 },
    bld_i_iron_mine:         { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.72 },
    bld_i_coal_mine:         { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.66 },
    bld_i_furnace:           { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.80 },
    bld_i_cement:            { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.62 },
    bld_i_glass:             { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.32, doorOffY: 0.70 },
    bld_i_academy:           { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.40, doorOffY: 0.70 },
    bld_i_observatory:       { footInsetRatio: 0.04, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.80 },
    bld_i_mint:              { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.70 },
    bld_i_port:              { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.70 },
    bld_i_fortress:          { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 1, doorOffX: 0.44, doorOffY: 0.76 },
    bld_i_printing:          { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.72 },
    bld_i_boiler:            { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.64 },
    // Ocean (10)
    bld_i_ocean_house:       { footInsetRatio: 0.05, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.74, doorOffY: 0.68 },
    bld_i_ocean_insula:      { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.78 },
    bld_i_ocean_turbine:     { footInsetRatio: 0.04, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.30 },
    bld_i_ocean_silo:        { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.68 },
    bld_i_ocean_furnace:     { footInsetRatio: 0.04, shadowRxRatio: 0.40, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.62 },
    bld_i_ocean_academy:     { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.54 },
    bld_i_ocean_observatory: { footInsetRatio: 0.04, shadowRxRatio: 0.36, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.54, doorOffY: 0.18 },
    bld_i_ocean_port:        { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.52, doorOffY: 0.68 },
    bld_i_ocean_fortress:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.74 },
    bld_i_ocean_boiler:      { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.72 },
    // Props (2)
    bld_i_prop_steel:        { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_i_prop_gears:        { footInsetRatio: 0.06, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    // Wonders (4)
    bld_i_wonder_land_s1:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_land_s2:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_ocean_s1:   { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_ocean_s2:   { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 }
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
      : Math.round(dh * (meta.footInsetRatio !== undefined ? meta.footInsetRatio : 0.04));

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

  // ----- 住房：石砌连屋 / 帝国公寓（秋末至隆冬平滑点亮温馨 4×4 Bayer 暖窗） -----
  function drawIronHouseSprite(ctx, x, y, isInsula, isOcean, lanternGlow, scale = 1) {
    const key = isOcean
      ? (isInsula ? 'bld_i_ocean_insula' : 'bld_i_ocean_house')
      : (isInsula ? 'bld_i_insula' : 'bld_i_house');
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (box && (glow > 0.08 || isOcean)) {
      const eff = isOcean ? Math.max(0.28, glow) : glow;
      const r = Math.max(7, Math.round((isInsula ? 20 : 14) * scale * (0.65 + eff * 0.45)));
      const col = isOcean ? 'rgba(56, 189, 248, 0.62)' : 'rgba(251, 191, 36, 0.70)';
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, col, 0.24 + eff * 0.42);
      if (glow > 0.16 && scale >= 0.38) {
        const winCol = isOcean ? '#bae6fd' : '#fef08a';
        const winCore = isOcean ? '#67e8f9' : '#fde047';
        const sz = scale >= 0.62 ? 2 : 1;
        px(ctx, box.doorX - 1, box.doorY - 1, winCore, sz, sz);
        if (isInsula) {
          const w1x = box.x + Math.round(box.w * 0.62);
          const w1y = box.y + Math.round(box.h * 0.46);
          const w2x = box.x + Math.round(box.w * 0.34);
          const w2y = box.y + Math.round(box.h * 0.46);
          px(ctx, w1x, w1y, winCol, sz, sz);
          px(ctx, w2x, w2y, winCore, sz, sz);
          if (scale >= 0.62) {
            px(ctx, w1x, box.y + Math.round(box.h * 0.62), winCore, 2, 2);
            drawBayerPixelLight(ctx, w1x + 1, w1y + 1, Math.round(12 * scale), col, 0.26 + eff * 0.34);
          }
        }
      }
    }
    return box;
  }

  // ----- 帝国铸币厂 / 深海铭币署 -----
  function drawIronMintSprite(ctx, x, y, t, isOcean, lanternGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_silo' : 'bld_i_mint';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.78)' : 'rgba(253, 224, 71, 0.80)', 0.66);
    } else if (glow > 0.12 || isOcean) {
      const eff = isOcean ? Math.max(0.32, glow) : glow;
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + eff * 8) * scale),
        isOcean ? 'rgba(253, 230, 138, 0.52)' : 'rgba(251, 191, 36, 0.64)', 0.24 + eff * 0.36);
    }
    if (scale >= 0.65) {
      const gl = Math.sin(t * 4.4) > 0.2 ? '#fef08a' : (isOcean ? '#67e8f9' : '#f59e0b');
      px(ctx, box.footX - 1, box.y + Math.round(box.h * (isOcean ? 0.24 : 0.28)), gl, 2, 2);
    }
    return box;
  }

  // ----- 帝国印书坊 / 声纹铭印厅 -----
  function drawIronPrintingSprite(ctx, x, y, t, isOcean, lanternGlow, boosted, flash, scale = 1, isHovered = false, oceanKey = 'bld_i_ocean_academy') {
    const key = isOcean ? oceanKey : 'bld_i_printing';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (flash > 0 || boosted) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(22 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.72)' : 'rgba(153, 246, 228, 0.68)', flash > 0 ? 0.64 : 0.44);
    } else if (glow > 0.12 || isOcean) {
      const eff = isOcean ? Math.max(0.30, glow) : glow;
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((11 + eff * 7) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.56)' : 'rgba(251, 191, 36, 0.60)', 0.22 + eff * 0.34);
    }
    if (scale >= 0.65 && (boosted || Math.sin(t * 3.8) > 0.4)) {
      const sx = box.x + Math.round(box.w * 0.52);
      const sy = box.y + Math.round(box.h * 0.20) - Math.round(((t * 10) % 10) * scale);
      px(ctx, sx, sy, isOcean ? '#bae6fd' : '#fef9c3', 2, 1);
    }
    return box;
  }

  // ----- 战地医馆 / 深海疗愈舱（翡翠医疗十字信标） -----
  function drawIronHospitalSprite(ctx, x, y, t, isOcean, lanternGlow, scale = 1) {
    const key = isOcean ? 'bld_i_ocean_house' : 'bld_i_house';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const pulse = Math.sin(t * 3.6) * 0.5 + 0.5;
    const cx = box.footX;
    const cy = box.y + Math.round(box.h * 0.28);
    if (scale >= 0.62) {
      drawOutlinedRect(ctx, cx - 4, cy - 4, 9, 9, isOcean ? '#0f2937' : '#f8fafc', isOcean ? '#0a161d' : '#1e293b');
      const crossCol = isOcean ? (pulse > 0.4 ? '#34d399' : '#2dd4bf') : '#10b981';
      px(ctx, cx - 1, cy - 3, crossCol, 3, 7);
      px(ctx, cx - 3, cy - 1, crossCol, 7, 3);
      if (glow > 0.12 || isOcean) {
        drawBayerPixelLight(ctx, cx, cy, Math.round((12 + glow * 6) * scale), 'rgba(52, 211, 153, 0.58)', 0.32 + glow * 0.24);
      }
    } else if (glow > 0.12 || isOcean) {
      px(ctx, cx, cy, '#34d399', 2, 2);
    }
    return box;
  }

  // ----- 实验蒸汽锅炉 / 热泉压气动力机（活塞节律洁白蒸汽脉冲 / 碧金热泉气泡柱） -----
  function drawIronBoilerSprite(ctx, x, y, t, isOcean, lanternGlow, active, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_boiler' : 'bld_i_boiler';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const cadence = Math.pow(Math.max(0, Math.sin(t * (active ? 6.2 : 3.4))), 2);
    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((15 + glow * 9 + cadence * 3) * scale),
        'rgba(56, 189, 248, 0.68)', 0.44 + glow * 0.22);
      if (scale >= 0.62) {
        px(ctx, box.doorX - 1, box.doorY, cadence > 0.45 ? '#fef9c3' : '#67e8f9', 2, 2);
      }
      // 碧金热泉高压气泡柱（水下严禁空气烟雾！）
      const v1x = box.x + Math.round(box.w * 0.36);
      const v2x = box.x + Math.round(box.w * 0.68);
      const vy = box.y + Math.round(box.h * 0.14);
      const cnt = scale >= 0.65 ? 7 : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * (active ? 1.65 : 0.95) + k / cnt) % 1;
        const vx = (k % 2 === 0 ? v1x : v2x) + Math.round(Math.sin(t * 3.6 + k * 2.1) * (1.8 + ph * 2.8) * scale);
        const by = vy - Math.round(ph * 24 * scale);
        const sz = (k % 3 === 0 && scale >= 0.65) ? 2 : 1;
        const col = k % 3 === 0 ? '#fef9c3' : (k % 2 === 0 ? '#e0f2fe' : '#2dd4bf');
        px(ctx, vx, by, col, sz, sz);
      }
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((14 + glow * 10 + cadence * 3) * scale),
        'rgba(251, 146, 60, 0.74)', 0.46 + glow * 0.24);
      if (scale >= 0.62) {
        px(ctx, box.doorX - 1, box.doorY, cadence > 0.35 ? '#ffffff' : '#fef08a', 2, 2);
      }
      // 活塞节律洁白蒸汽团（一团团膨胀升腾！）
      const stX = box.x + Math.round(box.w * 0.64);
      const stY = box.y + Math.round(box.h * 0.08);
      const puffs = scale >= 0.65 ? 6 : 3;
      for (let k = 0; k < puffs; k++) {
        const ph = (t * (active ? 1.28 : 0.72) + k / puffs) % 1;
        const sx = stX + Math.round(Math.sin(t * 2.8 + k * 2.0) * (1.5 + ph * 5.0) * scale);
        const sy = stY - Math.round((2 + ph * 23) * scale);
        const pw = Math.max(2, Math.round((2.2 + ph * 3.6) * scale));
        const phH = Math.max(1, Math.round((1.8 + ph * 2.2) * scale));
        const col = ph > 0.72 ? 'rgba(241,245,249,0.42)' : (ph > 0.38 ? 'rgba(248,250,252,0.74)' : 'rgba(255,255,255,0.92)');
        px(ctx, sx - Math.floor(pw / 2), sy, col, pw, phH);
      }
    }
    return box;
  }

  // ----- 深井铁矿 / 煤矿竖井（陆） ↔ 裂谷铁矿井 / 硫碳井（海） -----
  function drawIronMineSprite(ctx, x, y, t, isCoal, isOcean, lanternGlow, scale = 1, isHovered = false) {
    const key = isOcean
      ? (isCoal ? 'bld_i_ocean_silo' : 'bld_i_ocean_furnace')
      : (isCoal ? 'bld_i_coal_mine' : 'bld_i_iron_mine');
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const pulse = Math.sin(t * 4.5 + (isCoal ? 1.7 : 0)) * 0.5 + 0.5;
    if (glow > 0.10 || isOcean) {
      const eff = isOcean ? Math.max(0.32, glow) : glow;
      const col = isOcean
        ? (isCoal ? 'rgba(45, 212, 191, 0.58)' : 'rgba(251, 146, 60, 0.52)')
        : (isCoal ? 'rgba(251, 191, 36, 0.60)' : 'rgba(249, 115, 22, 0.56)');
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((11 + eff * 8) * scale), col, 0.24 + eff * 0.34);
    }
    if (scale >= 0.65 && pulse > 0.4) {
      px(ctx, box.doorX, box.doorY - 1, isOcean ? '#bae6fd' : '#fef08a', 2, 2);
    }
    return box;
  }

  // ----- 双轴鼓风高炉 / 双轴热泉高炉（炽烈脉动风口 + 扩张上升像素烟圈 / 碧金热泉气泡柱！） -----
  function drawIronFurnaceSprite(ctx, x, y, t, isOcean, lanternGlow, steelActive, boosted, flare, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_furnace' : 'bld_i_furnace';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const pulse = Math.sin(t * (steelActive ? 11.5 : 7.5)) * 0.5 + 0.5;
    const intensity = (steelActive ? 1.32 : 1.0) * (boosted ? 1.18 : 1.0) + Math.min(0.42, flare * 0.5);
    const glowR = Math.round((18 + glow * 10) * scale * intensity);

    if (isOcean) {
      // 脉动碧金热泉压力炉核
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR,
        steelActive ? 'rgba(56, 189, 248, 0.80)' : 'rgba(45, 212, 191, 0.66)',
        (steelActive ? 0.58 : 0.46) + glow * 0.16);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.36), Math.round(glowR * 0.66),
        'rgba(254, 240, 138, 0.64)', (steelActive ? 0.46 : 0.28) + pulse * 0.14);
      if (scale >= 0.58) {
        px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.45 ? '#fef9c3' : '#67e8f9', 3, 2);
      }
      // 碧金热泉扩张气泡羽柱（严禁空气烟雾！）
      const ventX = box.footX;
      const ventY = box.y + Math.round(box.h * 0.10);
      const cnt = scale >= 0.65 ? (steelActive ? 8 : 5) : 3;
      for (let k = 0; k < cnt; k++) {
        const ph = (t * (steelActive ? 1.75 : 1.15) + k / cnt) % 1;
        const bx = ventX + Math.round(Math.sin(t * 4.2 + k * 1.9) * (2.0 + ph * 3.2) * scale);
        const by = ventY - Math.round(ph * 25 * scale);
        const col = steelActive ? (k % 3 === 0 ? '#fef9c3' : '#7dd3fc') : (k % 2 === 0 ? '#e0f2fe' : '#5eead4');
        const sz = (k % 2 === 0 && scale >= 0.65) ? 2 : 1;
        px(ctx, bx, by, col, sz, sz);
      }
    } else {
      // 炽烈脉动鼓风口（深橙 ↔ 白炽金）
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR,
        steelActive ? 'rgba(251, 146, 60, 0.84)' : 'rgba(249, 115, 22, 0.70)',
        (steelActive ? 0.58 : 0.48) + glow * 0.18);
      if (steelActive || pulse > 0.45) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.12), Math.round(glowR * 0.58),
          'rgba(254, 240, 138, 0.72)', 0.44 + pulse * 0.20);
      }
      if (scale >= 0.56) {
        const coreW = scale >= 0.75 ? 4 : 2;
        px(ctx, box.doorX - Math.floor(coreW / 2), box.doorY - 1, pulse > 0.55 ? '#ffffff' : '#fef08a', coreW, 2);
        px(ctx, box.doorX - Math.floor(coreW / 2) - 1, box.doorY, '#f97316', coreW + 2, 1);
      }
      // 扩张上升像素烟圈（空心像素椭圆环随高度舒展飘散！）
      const chimX = box.x + Math.round(box.w * 0.48);
      const chimY = box.y + Math.round(box.h * 0.08);
      const rings = scale >= 0.62 ? 4 : 2;
      for (let k = 0; k < rings; k++) {
        const ph = (t * (steelActive ? 0.92 : 0.64) + k / rings) % 1;
        const rx = Math.max(2, Math.round((2.0 + ph * 4.5) * scale));
        const ry = Math.max(1, Math.round((1.0 + ph * 1.8) * scale));
        const sx = chimX + Math.round(Math.sin(t * 2.2 + k * 1.9) * (1.8 + ph * 4.5) * scale);
        const sy = chimY - Math.round((2 + ph * 22) * scale);
        const alpha = (1 - ph) * 0.78;
        const col = `rgba(226, 232, 240, ${alpha.toFixed(2)})`;
        px(ctx, sx - rx + 1, sy - ry, col, rx * 2 - 2, 1);
        px(ctx, sx - rx + 1, sy + ry, col, rx * 2 - 2, 1);
        px(ctx, sx - rx, sy - ry + 1, col, 1, Math.max(1, ry * 2 - 1));
        px(ctx, sx + rx - 1, sy - ry + 1, col, 1, Math.max(1, ry * 2 - 1));
      }
      if (scale >= 0.62 && (steelActive || boosted || pulse > 0.5)) {
        const spCnt = steelActive ? 4 : 2;
        for (let s = 0; s < spCnt; s++) {
          const ph = (t * 1.55 + s * 0.27) % 1;
          const ex = chimX + Math.round(Math.cos(t * 6.5 + s * 2.2) * 6 * scale);
          const ey = chimY - Math.round(ph * 20 * scale);
          px(ctx, ex, ey, s === 0 ? '#ffffff' : '#fef08a', 1, 1);
        }
      }
    }
    return box;
  }

  // ----- 水泥磨坊 / 火山灰磨室 -----
  function drawIronCementSprite(ctx, x, y, t, isOcean, lanternGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_turbine' : 'bld_i_cement';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(22 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.72)' : 'rgba(226, 232, 240, 0.74)', 0.62);
    } else if (glow > 0.12) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + glow * 6) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.52)' : 'rgba(251, 191, 36, 0.54)', 0.22 + glow * 0.30);
    }
    if (!isOcean && scale >= 0.65) {
      const chimX = box.x + Math.round(box.w * 0.72);
      const chimY = box.y + Math.round(box.h * 0.14);
      for (let k = 0; k < 3; k++) {
        const ph = (t * 0.65 + k / 3) % 1;
        px(ctx, chimX + Math.round(Math.sin(t * 2 + k * 2) * 2.5 * scale), chimY - Math.round(ph * 14 * scale), 'rgba(226,232,240,0.58)', 2, 1);
      }
    } else if (isOcean && scale >= 0.65) {
      const ang = t * 5.0;
      px(ctx, box.x + Math.round(box.w * 0.32) + Math.round(Math.cos(ang) * 2), box.y + Math.round(box.h * 0.68) + Math.round(Math.sin(ang) * 2), '#67e8f9', 2, 2);
    }
    return box;
  }

  // ----- 玻璃工坊 / 晶镜熔室（闪烁青色光学晶光！） -----
  function drawIronGlassSprite(ctx, x, y, t, isOcean, lanternGlow, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_academy' : 'bld_i_glass';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const pulse = Math.sin(t * 5.4) * 0.5 + 0.5;
    const gx = box.x + Math.round(box.w * (isOcean ? 0.52 : 0.78));
    const gy = box.y + Math.round(box.h * (isOcean ? 0.36 : 0.66));
    drawBayerPixelLight(ctx, gx, gy, Math.round((12 + glow * 7) * scale), 'rgba(56, 189, 248, 0.64)', 0.42 + glow * 0.16 + pulse * 0.12);
    if (scale >= 0.65 && pulse > 0.3) {
      px(ctx, gx, gy - 2, '#e0f2fe', 1, 5);
      px(ctx, gx - 2, gy, '#e0f2fe', 5, 1);
      px(ctx, gx, gy, '#ffffff', 1, 1);
    }
    if (!isOcean && glow > 0.14) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((11 + glow * 6) * scale), 'rgba(251, 146, 60, 0.60)', 0.26 + glow * 0.30);
    }
    return box;
  }

  // ----- 帝国学院 / 深海博物总院 -----
  function drawIronAcademySprite(ctx, x, y, t, isOcean, lanternGlow, powered, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_academy' : 'bld_i_academy';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(26 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.76)' : 'rgba(153, 246, 228, 0.72)', 0.64);
    } else if (glow > 0.10 || powered || isOcean) {
      const eff = isOcean ? Math.max(0.32, glow) : glow;
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((13 + eff * 8) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.58)' : (powered ? 'rgba(125, 211, 252, 0.54)' : 'rgba(251, 191, 36, 0.58)'),
        0.26 + eff * 0.32);
    }
    if (powered && scale >= 0.65) {
      const dy = box.y + Math.round(box.h * 0.22);
      if (Math.sin(t * 4.2) > 0.25) {
        px(ctx, box.footX, dy - 2, '#bae6fd', 1, 5);
        px(ctx, box.footX - 2, dy, '#bae6fd', 5, 1);
      }
    }
    return box;
  }

  // ----- 光学观星台 / 晶镜观潮台（穹顶狭缝旋转高光闪烁 + 细腻星仪扫射光束！） -----
  function drawIronObservatorySprite(ctx, x, y, t, isOcean, lanternGlow, powered, boosted, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_observatory' : 'bld_i_observatory';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const lensX = box.x + Math.round(box.w * (isOcean ? 0.54 : 0.62));
    const lensY = box.y + Math.round(box.h * (isOcean ? 0.18 : 0.22));
    const pulse = Math.sin(t * 4.0) * 0.5 + 0.5;

    // 穹顶狭缝旋转金属高光闪烁
    if (scale >= 0.55) {
      const slitSweep = Math.sin(t * (powered ? 1.8 : 0.9));
      const sx = box.footX + Math.round(slitSweep * box.w * 0.18);
      const sy = box.y + Math.round(box.h * 0.24);
      px(ctx, sx, sy - 2, isOcean ? '#67e8f9' : '#e0f2fe', 1, Math.max(3, Math.round(6 * scale)));
      if (pulse > 0.4) px(ctx, sx, sy, '#ffffff', 2, 1);
    }

    if (powered || boosted || flash > 0 || glow > 0.14 || isOcean) {
      const r = Math.round(((flash > 0 ? 28 : (powered || boosted ? 22 : 14 + glow * 6)) + pulse * 3) * scale);
      const col = isOcean ? 'rgba(56, 189, 248, 0.74)' : 'rgba(125, 211, 252, 0.68)';
      drawBayerPixelLight(ctx, lensX, lensY, r, col, flash > 0 ? 0.66 : (powered || boosted ? 0.54 : 0.32 + glow * 0.24));
      if (scale >= 0.55 && (powered || boosted || flash > 0 || glow > 0.4)) {
        const beamAng = isOcean ? (-0.5 + Math.sin(t * 1.1) * 0.35) : (-0.75 + Math.sin(t * 0.85) * 0.30);
        drawBayerRotatingBeam(ctx, lensX, lensY, beamAng, Math.round(38 * scale), 0.18,
          isOcean ? 'rgba(103, 232, 249, 0.48)' : 'rgba(224, 242, 254, 0.48)', 0.42 + glow * 0.18);
        px(ctx, lensX, lensY - 2, '#ffffff', 1, 5);
        px(ctx, lensX - 2, lensY, '#ffffff', 5, 1);
      }
    }
    return box;
  }

  // ----- 铁箍粮仓 / 钢骨保鲜仓 -----
  function drawIronSiloSprite(ctx, x, y, isOcean, lanternGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_silo' : 'bld_i_silo';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.74)' : 'rgba(254, 240, 138, 0.74)', 0.62);
    } else if (glow > 0.14) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((11 + glow * 6) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.52)' : 'rgba(251, 191, 36, 0.52)', 0.20 + glow * 0.30);
    }
    return box;
  }

  // ----- 水车磨坊 / 潮汐轮机站（旋转 6 辐水车轮+飞溅水花 / 双对转 4 叶涡轮+电流光环，动力模式明显提速！） -----
  function drawIronWatermillSprite(ctx, x, y, t, isOcean, lanternGlow, powerSlots, totalMills, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_turbine' : 'bld_i_watermill';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const isPowerMode = powerSlots > 0;
    const spinSpd = isPowerMode ? 7.8 : 3.2;

    if (isOcean) {
      // 双对转 4 叶涡轮转子 + 脉动青电水流光环
      const t1x = box.x + Math.round(box.w * 0.30);
      const t2x = box.x + Math.round(box.w * 0.70);
      const ty = box.y + Math.round(box.h * 0.66);
      const rad = Math.max(3, Math.round(6.5 * scale));
      const bladeCol = isPowerMode ? '#38bdf8' : '#2dd4bf';
      const tipCol = isPowerMode ? '#ffffff' : '#ccfbf1';

      // 脉冲电青水流外环
      const ringR = rad + Math.round((1.5 + Math.sin(t * (isPowerMode ? 8 : 3.5)) * 1.2) * scale);
      for (let a = 0; a < 10; a++) {
        const ang = (a / 10) * Math.PI * 2 + t * (isPowerMode ? 2.8 : 1.1);
        if ((a & 1) === 0 || isPowerMode) {
          px(ctx, t1x + Math.round(Math.cos(ang) * ringR), ty + Math.round(Math.sin(ang) * ringR * 0.78), 'rgba(103, 232, 249, 0.76)', 1, 1);
          px(ctx, t2x + Math.round(Math.cos(-ang) * ringR), ty + Math.round(Math.sin(-ang) * ringR * 0.78), 'rgba(103, 232, 249, 0.76)', 1, 1);
        }
      }
      // 4 叶对转转子
      for (let k = 0; k < 4; k++) {
        const a1 = t * spinSpd + (k * Math.PI) / 2;
        const a2 = -t * spinSpd + (k * Math.PI) / 2;
        for (let r = 2; r <= rad; r += 2) {
          px(ctx, t1x + Math.round(Math.cos(a1) * r), ty + Math.round(Math.sin(a1) * r * 0.78), r >= rad - 1 ? tipCol : bladeCol, 2, 1);
          px(ctx, t2x + Math.round(Math.cos(a2) * r), ty + Math.round(Math.sin(a2) * r * 0.78), r >= rad - 1 ? tipCol : bladeCol, 2, 1);
        }
      }
      px(ctx, t1x - 1, ty - 1, '#0f172a', 3, 3);
      px(ctx, t1x, ty, tipCol, 1, 1);
      px(ctx, t2x - 1, ty - 1, '#0f172a', 3, 3);
      px(ctx, t2x, ty, tipCol, 1, 1);

      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.34), Math.round((isPowerMode ? 24 : 15) * scale),
        isPowerMode ? 'rgba(56, 189, 248, 0.72)' : 'rgba(45, 212, 191, 0.52)', isPowerMode ? 0.58 : 0.40);
    } else {
      // 陆地 6 辐旋转像素水车轮 + 飞溅碧白水花
      const wx = box.x + Math.round(box.w * 0.76);
      const wy = box.y + Math.round(box.h * 0.64);
      const rad = Math.max(3, Math.round(7.5 * scale));
      // 深铁轮缘
      for (let a = 0; a < 12; a++) {
        const ang = (a / 12) * Math.PI * 2;
        px(ctx, wx + Math.round(Math.cos(ang) * rad), wy + Math.round(Math.sin(ang) * rad * 0.92), '#1e293b', 2, 2);
      }
      // 6 根旋转像素轮辐
      for (let k = 0; k < 6; k++) {
        const ang = t * spinSpd + (k * Math.PI) / 3;
        const spokeCol = isPowerMode ? (k % 2 === 0 ? '#bae6fd' : '#64748b') : (k % 2 === 0 ? '#d97706' : '#92400e');
        for (let r = 2; r <= rad; r += 2) {
          px(ctx, wx + Math.round(Math.cos(ang) * r), wy + Math.round(Math.sin(ang) * r * 0.92), spokeCol, 1, 1);
        }
        // 轮缘拨水桨叶
        px(ctx, wx + Math.round(Math.cos(ang) * (rad + 1)), wy + Math.round(Math.sin(ang) * (rad + 1) * 0.92), isPowerMode ? '#38bdf8' : '#cbd5e1', 2, 1);
      }
      px(ctx, wx - 1, wy - 1, '#0f172a', 3, 3);
      px(ctx, wx, wy, isPowerMode ? '#7dd3fc' : '#facc15', 1, 1);

      // 飞溅碧白像素水花
      const dropCnt = scale >= 0.62 ? (isPowerMode ? 7 : 4) : 2;
      for (let k = 0; k < dropCnt; k++) {
        const ph = (t * (isPowerMode ? 2.5 : 1.35) + k / dropCnt) % 1;
        const sx = wx + Math.round((Math.cos(k * 2.1 + t * 4.5) * 6.5) * scale);
        const sy = wy + Math.round((rad + 1 - Math.sin(ph * Math.PI) * 8) * scale);
        px(ctx, sx, sy, k % 2 === 0 ? '#e0f2fe' : '#38bdf8', 2, 1);
      }
      if (isPowerMode) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(20 * scale), 'rgba(56, 189, 248, 0.56)', 0.46);
      } else if (glow > 0.14) {
        drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + glow * 6) * scale), 'rgba(251, 191, 36, 0.56)', 0.24 + glow * 0.30);
      }
    }
    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale), 'rgba(125, 211, 252, 0.76)', 0.64);
    }
    return box;
  }

  // ----- 铁壁要塞 / 深海钢堡（飘扬帝国猩红金边像素战旗 / 深海脉冲流旗与青金灯标） -----
  function drawIronFortressSprite(ctx, x, y, t, isOcean, lanternGlow, boosted, hasRaid, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_fortress' : 'bld_i_fortress';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));

    // 塔顶飘扬旗帜 / 深海流旗
    if (scale >= 0.42) {
      const fx = box.x + Math.round(box.w * (isOcean ? 0.50 : 0.48));
      const fy = box.y + Math.round(box.h * 0.12);
      const poleH = Math.max(5, Math.round(9 * scale));
      const w1 = Math.round(Math.sin(t * 5.2 + x * 0.1));
      const w2 = Math.round(Math.sin(t * 5.2 + x * 0.1 - 1.4));
      px(ctx, fx, fy - poleH, '#0f172a', 1, poleH);
      if (isOcean) {
        px(ctx, fx + 1, fy - poleH + (w1 > 0 ? 1 : 0), '#0284c7', Math.max(2, Math.round(4 * scale)), 2);
        px(ctx, fx + 1 + Math.max(2, Math.round(4 * scale)), fy - poleH + (w2 > 0 ? 1 : 0), '#67e8f9', Math.max(2, Math.round(3 * scale)), 2);
      } else {
        px(ctx, fx + 1, fy - poleH + (w1 > 0 ? 1 : 0), '#b91c1c', Math.max(2, Math.round(4 * scale)), 3);
        px(ctx, fx + 1, fy - poleH + 1 + (w1 > 0 ? 1 : 0), '#facc15', Math.max(2, Math.round(4 * scale)), 1);
        px(ctx, fx + 1 + Math.max(2, Math.round(4 * scale)), fy - poleH + (w2 > 0 ? 1 : 0), '#dc2626', Math.max(2, Math.round(3 * scale)), 2);
      }
    }

    if (hasRaid || flash > 0 || boosted) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.44), Math.round(26 * scale),
        hasRaid ? 'rgba(244, 63, 94, 0.70)' : (isOcean ? 'rgba(56, 189, 248, 0.66)' : 'rgba(251, 113, 133, 0.58)'),
        hasRaid || flash > 0 ? 0.62 : 0.44);
    } else if (glow > 0.12 || isOcean) {
      const eff = isOcean ? Math.max(0.32, glow) : glow;
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + eff * 8) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.58)' : 'rgba(251, 191, 36, 0.58)', 0.24 + eff * 0.34);
    }
    return box;
  }

  // ----- 帝国大港 / 洋流总港（港头飘扬燕尾商旗 / 深海青金航标） -----
  function drawIronPortSprite(ctx, x, y, t, isOcean, lanternGlow, flash, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_port' : 'bld_i_port';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));

    if (scale >= 0.42) {
      const fx = box.x + Math.round(box.w * (isOcean ? 0.66 : 0.72));
      const fy = box.y + Math.round(box.h * 0.18);
      const poleH = Math.max(5, Math.round(8 * scale));
      const w1 = Math.round(Math.sin(t * 4.8 + 1.1));
      px(ctx, fx, fy - poleH, '#0f172a', 1, poleH);
      if (isOcean) {
        const pulse = Math.sin(t * 4.4) > 0;
        px(ctx, fx - 1, fy - poleH - 1, pulse ? '#fef9c3' : '#67e8f9', 3, 2);
      } else {
        px(ctx, fx + 1, fy - poleH + (w1 > 0 ? 1 : 0), '#0284c7', Math.max(2, Math.round(4 * scale)), 3);
        px(ctx, fx + 1, fy - poleH + 1 + (w1 > 0 ? 1 : 0), '#fde047', Math.max(2, Math.round(4 * scale)), 1);
      }
    }

    if (flash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(24 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.74)' : 'rgba(254, 240, 138, 0.74)', 0.62);
    } else if (glow > 0.12 || isOcean) {
      const eff = isOcean ? Math.max(0.32, glow) : glow;
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + eff * 8) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.58)' : 'rgba(251, 191, 36, 0.58)', 0.24 + eff * 0.34);
    }
    return box;
  }

  // ----- 四阶铁器奇观：星仪大图书馆与钢铁灯塔 / 裂谷钢骨观测穹顶（冬日冷昼下光束璀璨横扫！） -----
  function drawIronWonder(ctx, x, y, ws, t, isOcean, lanternGlow, isOverview = false, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const pulseBoost = sceneSim.wonderPulse > 0 ? 1.35 : 1.0;

    if (ws <= 0) {
      const sc = isOverview ? 0.52 : 1.0;
      const rx = Math.round(26 * sc);
      const ry = Math.round(9 * sc);
      const cy = iy - Math.round(5 * sc);
      drawPixelOvalShadow(ctx, ix, cy + Math.round(3 * sc), rx + 2, ry + 1);
      const stFill = isOcean ? '#1e3a4c' : '#94a3b8';
      const stHi = isOcean ? '#67e8f9' : '#e2e8f0';
      const stBd = isOcean ? '#0a161d' : '#1e293b';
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
        px(ctx, pxX - 1, pxY - poleH, stBd, 3, poleH + 1);
        px(ctx, pxX, pxY - poleH + 1, isOcean ? '#0284c7' : '#475569', 1, poleH - 1);
        px(ctx, pxX + 1, pxY - poleH, isOcean ? '#67e8f9' : (i % 2 === 0 ? '#facc15' : '#38bdf8'), Math.max(2, Math.round(3 * sc)), 2);
      }
      drawBayerPixelLight(ctx, ix, cy - Math.round(2 * sc), Math.round((isOverview ? 16 : 26) * pulseBoost),
        isOcean ? 'rgba(56, 189, 248, 0.46)' : 'rgba(254, 240, 138, 0.44)',
        (0.34 + Math.sin(t * 2.8) * 0.08) * pulseBoost);
      if (isHovered) {
        ctx.save();
        ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 2]);
        ctx.strokeRect(ix - rx - 4.5, cy - ry - poleH - 2.5, (rx + 4) * 2 + 1, ry * 2 + poleH + 6);
        ctx.restore();
      }
      return null;
    }

    const isS2 = ws >= 3;
    const key = isOcean
      ? (isS2 ? 'bld_i_wonder_ocean_s2' : 'bld_i_wonder_ocean_s1')
      : (isS2 ? 'bld_i_wonder_land_s2' : 'bld_i_wonder_land_s1');

    let sc;
    if (isOverview) {
      sc = ws === 1 ? 0.46 : (ws === 2 ? 0.52 : (ws === 3 ? 0.54 : 0.58));
    } else {
      sc = ws === 1 ? 0.88 : (ws === 2 ? 0.96 : (ws === 3 ? 0.96 : 1.00));
    }

    if (ws >= 4) {
      const auraY = iy - Math.round(isOverview ? 18 : 34);
      const outerR = Math.round((isOverview ? 26 : 44) * (0.94 + Math.sin(t * 2.4) * 0.06) * pulseBoost);
      drawBayerPixelLight(ctx, ix, auraY, outerR,
        isOcean ? 'rgba(56, 189, 248, 0.48)' : 'rgba(251, 191, 36, 0.48)',
        (0.38 + glow * 0.20) * pulseBoost);
    }

    const box = drawBuildingSprite(ctx, key, ix, iy, sc, { isOcean, isHovered });
    if (!box) return null;

    const midY = box.y + Math.round(box.h * 0.42);
    if (ws === 1) {
      if (Math.sin(t * 5.2) > 0.2) {
        const gx = box.x + Math.round(box.w * (0.34 + 0.32 * (Math.cos(t * 1.4) * 0.5 + 0.5)));
        const gy = box.y + Math.round(box.h * 0.52);
        px(ctx, gx, gy - 2, '#e0f2fe', 1, 5);
        px(ctx, gx - 2, gy, '#e0f2fe', 5, 1);
      }
    } else if (ws === 2) {
      const lineY = box.y + Math.round(box.h * 0.64);
      const span = Math.round(box.w * 0.28);
      px(ctx, ix - span, lineY, isOcean ? '#67e8f9' : '#fde047', span * 2, 1);
      drawBayerPixelLight(ctx, ix, midY, Math.round(24 * sc * pulseBoost),
        isOcean ? 'rgba(56, 189, 248, 0.52)' : 'rgba(251, 191, 36, 0.48)',
        (0.36 + Math.sin(t * 3.1) * 0.10) * pulseBoost);
    } else if (ws === 3) {
      const ringY = box.y + Math.round(box.h * 0.34);
      drawBayerPixelLight(ctx, ix, ringY, Math.round(28 * sc * pulseBoost),
        isOcean ? 'rgba(56, 189, 248, 0.60)' : 'rgba(251, 191, 36, 0.58)',
        (0.46 + Math.sin(t * 4.2) * 0.12) * pulseBoost);
      for (let k = 0; k < 4; k++) {
        const ang = t * 2.6 + (k * Math.PI * 2) / 4;
        const sx = ix + Math.round(Math.cos(ang) * 14 * sc);
        const sy = ringY + Math.round(Math.sin(ang) * 6 * sc);
        px(ctx, sx, sy, k === 0 ? '#ffffff' : (isOcean ? '#67e8f9' : '#fef08a'), 2, 2);
      }
    } else if (ws >= 4) {
      const crownX = box.x + Math.round(box.w * (isOcean ? 0.52 : 0.50));
      const crownY = box.y + Math.round(box.h * 0.14);
      const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
      const beamLen = isOverview ? 64 : 150;
      const beamCol = isOcean ? 'rgba(103, 232, 249, 0.64)' : 'rgba(254, 243, 199, 0.68)';
      const beamStr = (0.48 + glow * 0.28) * pulseBoost;
      drawBayerRotatingBeam(ctx, crownX, crownY, sweepAng, beamLen, 0.16, beamCol, beamStr);
      drawBayerRotatingBeam(ctx, crownX, crownY, Math.PI - sweepAng, beamLen, 0.16, beamCol, beamStr);

      const coreR = Math.round((isOverview ? 12 : 19) * (0.92 + Math.sin(t * 3.4) * 0.08) * pulseBoost);
      drawBayerPixelLight(ctx, crownX, crownY, coreR,
        isOcean ? 'rgba(186, 230, 253, 0.82)' : 'rgba(254, 240, 138, 0.84)',
        (0.60 + glow * 0.18) * pulseBoost);
      px(ctx, crownX - 1, crownY - 1, '#ffffff', 3, 3);

      const moteCount = isOverview ? 5 : 10;
      for (let k = 0; k < moteCount; k++) {
        const ph = (t * 0.48 + k / moteCount) % 1;
        const mx = ix + Math.round(Math.sin(t * 1.9 + k * 2.3) * (isOverview ? 16 : 28));
        const my = box.y + Math.round(box.h * 0.52) - Math.round(ph * (isOverview ? 26 : 44));
        if (my < 1) continue;
        const col = (k % 3 === 0) ? '#ffffff' : (isOcean ? (k % 2 === 0 ? '#67e8f9' : '#bae6fd') : (k % 2 === 0 ? '#fef08a' : '#fbbf24'));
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

  // 帝都中枢动态喷泉（陆）/ 热泉动力环（海）
  function drawCapitalCenterpiece(ctx, x, y, t, isOcean, lanternGlow, hasPlaza, unified) {
    const ix = Math.round(x), iy = Math.round(y);
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    if (isOcean) {
      const pulse = Math.sin(t * 4.4) * 0.5 + 0.5;
      const glowR = hasPlaza ? Math.round(30 + glow * 18) : Math.round(16 + glow * 12);
      drawBayerPixelLight(ctx, ix, iy - 4, glowR,
        glow > 0.45 ? 'rgba(56, 189, 248, 0.68)' : 'rgba(103, 232, 249, 0.46)',
        0.38 + glow * 0.24);
      if (hasPlaza) {
        drawBayerPixelLight(ctx, ix, iy - 4, Math.round(glowR * 0.52),
          unified ? 'rgba(253, 224, 71, 0.56)' : 'rgba(251, 146, 60, 0.46)', 0.44);
      }
      px(ctx, ix - 4, iy - 5, pulse > 0.45 ? '#fef9c3' : '#67e8f9', 8, 2);
      const bCnt = hasPlaza ? 8 : 4;
      for (let i = 0; i < bCnt; i++) {
        const ph = (t * 0.85 + i / bCnt) % 1;
        const bx = ix + Math.round(Math.sin(t * 2.6 + i * 2.1) * (2.5 + ph * 4.5));
        const by = iy - 6 - Math.round(ph * (hasPlaza ? 26 : 16));
        px(ctx, bx, by, i % 2 === 0 ? '#bae6fd' : '#fef9c3', i % 3 === 0 ? 2 : 1, i % 3 === 0 ? 2 : 1);
      }
    } else if (hasPlaza) {
      for (let k = 0; k < 4; k++) {
        const ph = (t * 1.45 + k * 0.25) % 1;
        const ang = (k / 4) * Math.PI * 2 + t * 0.85;
        const sx = ix + Math.round(Math.cos(ang) * (4 + ph * 10));
        const sy = iy - 4 - Math.round(Math.sin(ph * Math.PI) * 9) + Math.round(Math.sin(ang) * 4);
        px(ctx, sx, sy, ph < 0.5 ? '#e0f2fe' : '#bae6fd', 2, 1);
      }
      px(ctx, ix - 2, iy - 6, '#e0f2fe', 4, 2);
      if (glow > 0.14 || unified) {
        drawBayerPixelLight(ctx, ix, iy - 2, unified ? 40 : Math.round(24 + glow * 14),
          unified ? 'rgba(253, 224, 71, 0.48)' : 'rgba(251, 191, 36, 0.48)', 0.28 + glow * 0.22);
      }
    }
  }

  // 帝国大港动态铁首卡拉克巨舰（spr_iron_carrack）/ 深海重钢潜水货艇（spr_iron_sub_freighter）
  function drawImperialShip(ctx, x, y, t, isOcean, lanternGlow, flipX, scale = 1, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y + Math.sin(t * 3.0 + x * 0.05) * 1.4);
    const dir = flipX ? -1 : 1;
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));

    // 尾迹水波 / 推进气泡流
    for (let k = 1; k <= 5; k++) {
      const wx = ix - dir * Math.round((12 + k * 5.2) * scale);
      const wy = iy + Math.round((4 + Math.sin(t * 5.2 + k * 1.1) * 1.4) * scale);
      if (isOcean) {
        px(ctx, wx - 1, wy - (k % 2), k % 2 === 0 ? 'rgba(186, 230, 253, 0.78)' : 'rgba(56, 189, 248, 0.68)', Math.max(2, Math.round(3.5 * scale)), 1);
      } else {
        px(ctx, wx - 2, wy, 'rgba(240, 249, 255, 0.84)', Math.max(2, Math.round((5 - k * 0.5) * scale)), 1);
      }
    }

    if (isHovered) {
      drawBayerPixelLight(ctx, ix, iy - Math.round(4 * scale), Math.round(26 * scale),
        isOcean ? 'rgba(56, 189, 248, 0.66)' : 'rgba(250, 204, 21, 0.64)', 0.54);
    }

    const key = isOcean ? 'spr_iron_sub_freighter' : 'spr_iron_carrack';
    const w = Math.round((isOcean ? 38 : 38) * scale);
    const h = Math.round((isOcean ? 24 : 30) * scale);
    const drawn = drawTrackedSprite(ctx, key, ix, iy - Math.round(h * 0.24), w, h, {
      isOcean, flipX, shadow: true, shadowRxRatio: 0.42, shadowRyRatio: 0.16, shadowYOff: -2
    });
    if (!drawn) {
      // 极简兜底（仅当资源尚未加载完成的极短帧内）
      drawPixelOval(ctx, ix, iy, Math.max(6, Math.round(14 * scale)), Math.max(3, Math.round(5 * scale)),
        isOcean ? '#1e293b' : '#78350f', isOcean ? '#64748b' : '#94a3b8', '#0f172a', '#060c14');
    }

    const prowX = ix + dir * Math.round(w * 0.42);
    if (isOcean) {
      drawBayerPixelLight(ctx, prowX, iy - Math.round(3 * scale), Math.round((11 + glow * 8) * scale),
        'rgba(103, 232, 249, 0.66)', 0.36 + glow * 0.24);
    } else if (glow > 0.12) {
      drawBayerPixelLight(ctx, prowX, iy - Math.round(4 * scale), Math.round((10 + glow * 8) * scale),
        'rgba(251, 191, 36, 0.66)', 0.24 + glow * 0.34);
    }
  }

  // 帝国驰道商车（spr_caravan_cart）/ 深海洋流货队（spr_ocean_convoy）
  function drawConvoySprite(ctx, x, y, t, isOcean, lanternGlow, flipX, scale = 0.72) {
    const ix = Math.round(x);
    const bounce = Math.abs(Math.sin(t * (isOcean ? 3.2 : 6.4) + x * 0.08)) * (isOcean ? 1.2 : 1.0);
    const iy = Math.round(y - bounce);
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : 0);
    const key = isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart';
    const w = Math.round(28 * scale);
    const h = Math.round((isOcean ? 20 : 22) * scale);
    const dir = flipX ? -1 : 1;

    // 尾迹尘土 / 气泡
    const trailX = ix - dir * Math.round(w * 0.48);
    px(ctx, trailX, Math.round(y + 2), isOcean ? 'rgba(125, 211, 252, 0.68)' : 'rgba(226, 232, 240, 0.60)', 2, 1);

    drawTrackedSprite(ctx, key, ix, iy - Math.round(h * 0.26), w, h, {
      isOcean, flipX, shadow: true, shadowRxRatio: 0.38, shadowRyRatio: 0.14
    });

    if (glow > 0.20 || isOcean) {
      const lx = ix + dir * Math.round(w * 0.35);
      drawBayerPixelLight(ctx, lx, iy - Math.round(h * 0.2), Math.round((7 + glow * 6) * scale),
        isOcean ? 'rgba(103, 232, 249, 0.56)' : 'rgba(253, 224, 71, 0.62)', 0.22 + glow * 0.34);
    }
  }

  // 环境生态精灵：陆地飞鸟群（spr_bird_flock）/ 深海珊瑚鱼群（spr_reef_fish）与发光水母（spr_jelly_glow）
  function drawAmbientWildlife(ctx, t, isOcean, seasonWeights, zoneId) {
    if (zoneId === 'steelworks') return; // 重工业熔炉区留给炉火烟环与水母绕行
    const list = sceneSim.wildlife;
    for (let i = 0; i < list.length; i++) {
      const a = list[i];
      if (!isOcean) {
        if (a.kind !== 'bird') continue;
        // 隆冬飞鸟稀少，春夏秋活跃翱翔
        const vis = clamp01(1 - seasonWeights.winter * 0.72);
        if (vis < 0.20) continue;
        const by = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
        const flipX = a.vx < 0;
        drawTrackedSprite(ctx, 'spr_bird_flock', a.x, by, 20, 14, {
          isOcean: false, flipX, alpha: vis * 0.92
        });
      } else {
        if (a.kind === 'bird') continue;
        if (a.kind === 'fish') {
          const fy = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
          drawTrackedSprite(ctx, 'spr_reef_fish', a.x, fy, 18, 14, {
            isOcean: true, flipX: a.vx < 0, alpha: 0.92
          });
        } else if (a.kind === 'jelly') {
          const pulse = Math.sin(t * 2.6 + a.seed);
          const jy = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
          const sx = 1 - pulse * 0.08;
          const sy = 1 + pulse * 0.08;
          drawBayerPixelLight(ctx, a.x, jy, 12, 'rgba(56, 189, 248, 0.42)', 0.34 + seasonWeights.winter * 0.16);
          drawTrackedSprite(ctx, 'spr_jelly_glow', a.x, jy, 16, 20, {
            isOcean: true, alpha: 0.88, scaleX: sx, scaleY: sy
          });
        }
      }
    }
  }

  // ----- 行省界碑拱门 / 深海海省信标台（三省旗帜 + 大一统金辉！） -----
  function drawProvinceMilestone(ctx, x, y, t, isOcean, lanternGlow, state, viewData, isHovered = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const glow = clamp01(typeof lanternGlow === 'number' ? lanternGlow : (lanternGlow ? 1 : 0));
    const provs = (viewData && viewData.provinces) || (state && state.provinces) || {};
    const unified = !!(viewData && viewData.unified) || !!(state && state.unified);
    const ids = ['north_iron', 'east_trade', 'south_granary'];

    if (unified) {
      drawBayerPixelLight(ctx, ix, iy - 6, 30, isOcean ? 'rgba(103, 232, 249, 0.62)' : 'rgba(253, 224, 71, 0.64)', 0.56);
    } else if (isHovered || glow > 0.14 || isOcean) {
      drawBayerPixelLight(ctx, ix, iy - 4, isHovered ? 24 : Math.round(14 + glow * 6),
        isOcean ? 'rgba(56, 189, 248, 0.54)' : 'rgba(251, 191, 36, 0.50)', isHovered ? 0.54 : 0.28 + glow * 0.22);
    }

    for (let i = 0; i < ids.length; i++) {
      const st = (provs[ids[i]] && provs[ids[i]].status) || 'independent';
      const fx = ix + (i - 1) * 11;
      const fy = iy - 14;
      const col = st === 'independent'
        ? '#64748b'
        : (st === 'occupied' ? '#f43f5e' : (st === 'purchased' ? '#f59e0b' : '#10b981'));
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
    if (sceneSim.provinceFlash > 0) {
      drawBayerPixelLight(ctx, ix, iy - 6, 26, isOcean ? 'rgba(103, 232, 249, 0.78)' : 'rgba(253, 224, 71, 0.78)', 0.66);
    }
  }

  // 有机像素农田（支持陆地铁犁大农场/真菌菌园/肉食牧架/水下轮作藻园）
  function drawEstateCropPlot(ctx, plot, plotSim, active, t, viewData) {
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

  function drawEstateFlumeEffects(ctx, L, t, hasMill, powerActive, isOcean) {
    const pts = L.canalPath;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1];
      for (let k = 0; k < 2; k++) {
        const u = ((t * (powerActive ? 0.92 : 0.50) + i * 0.31 + k * 0.5) % 1);
        const wx = Math.round(a[0] + (b[0] - a[0]) * u);
        const wy = Math.round(a[1] + (b[1] - a[1]) * u);
        px(ctx, wx - 2, wy, powerActive ? '#e0f2fe' : 'rgba(224,242,254,0.72)', 5, 1);
        if (powerActive) px(ctx, wx, wy + 2, isOcean ? '#38bdf8' : '#7dd3fc', 3, 1);
      }
    }
    if (!hasMill) return;
    if (powerActive || sceneSim.millFlash > 0) {
      const gx = L.millPad.x, gy = L.millPad.y;
      drawBayerPixelLight(ctx, gx - 12, gy, 24, isOcean ? 'rgba(56, 189, 248, 0.62)' : 'rgba(56, 189, 248, 0.56)', 0.50);
      for (let k = 0; k < 4; k++) {
        const shift = Math.round((t * 24 + k * 14) % 42);
        px(ctx, gx - 28 - shift, 100, isOcean ? '#67e8f9' : '#bae6fd', 4, 1);
        px(ctx, gx - 28 - shift, 130, isOcean ? '#67e8f9' : '#bae6fd', 4, 1);
      }
    }
  }

  // =========================================================================
  // 6. 23 物种真实精灵小人动画系统（10 大铁器时代岗位工具、货捆与交互）
  // =========================================================================
  function getJobDisplayName(jobId, profile) {
    if (profile && profile.jobNames && profile.jobNames[jobId]) return profile.jobNames[jobId];
    if (DATA && DATA.JOB_BY_ID && DATA.JOB_BY_ID[jobId]) return DATA.JOB_BY_ID[jobId].defaultName;
    return '帝国公民';
  }

  function drawVillagerBundle(ctx, x, y, kind, isOcean = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const bd = isOcean ? '#0a161d' : '#0f172a';
    if (kind === 'grain') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#0f766e' : '#eab308', bd);
      px(ctx, ix - 1, iy - 1, isOcean ? '#fef9c3' : '#fef08a', 3, 2);
    } else if (kind === 'steel') {
      drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#64748b', bd);
      px(ctx, ix - 2, iy - 1, '#e2e8f0', 4, 1);
    } else if (kind === 'coal') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#0e7490' : '#334155', bd);
      px(ctx, ix - 1, iy - 1, isOcean ? '#67e8f9' : '#94a3b8', 2, 2);
    } else if (kind === 'scroll') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#164e63' : '#fef3c7', bd);
      px(ctx, ix - 1, iy - 1, isOcean ? '#67e8f9' : '#0f766e', 3, 1);
    } else if (kind === 'cargo') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#1e3a4c' : '#475569', bd);
      px(ctx, ix - 1, iy - 1, isOcean ? '#67e8f9' : '#fde047', 3, 2);
    }
  }

  function drawVillagerTool(ctx, x, y, job, workPhase, flipX, isOcean) {
    const dir = flipX ? -1 : 1;
    const swing = Math.sin(workPhase);
    const ix = Math.round(x + dir * 10);
    const iy = Math.round(y - 2);
    const bd = isOcean ? '#0a161d' : '#0f172a';
    const arcHit = swing > 0.72;

    if (job === 'furnace_op') {
      // 精钢炉钳与白炽钢液闪光 + 锤击工作弧光
      const sy = Math.round(swing * 4);
      px(ctx, ix - 1, iy - 5 + sy, bd, 3, 9);
      px(ctx, ix, iy - 4 + sy, '#94a3b8', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 6 + sy, 5, 3, isOcean ? '#38bdf8' : '#fb923c', bd);
      px(ctx, ix + (dir > 0 ? 1 : -3), iy - 5 + sy, '#ffffff', 3, 1);
      if (arcHit) {
        const ax = ix + dir * 5;
        px(ctx, ax, iy - 7 + sy, isOcean ? '#67e8f9' : '#fef08a', 2, 1);
        px(ctx, ax + dir, iy - 5 + sy, '#ffffff', 1, 3);
      }
    } else if (job === 'cement_worker') {
      // 灰浆拌铲与水泥抹板
      const sy = Math.round(swing * 5);
      px(ctx, ix - 1, iy - 6 + sy, bd, 3, 9);
      px(ctx, ix, iy - 5 + sy, '#cbd5e1', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 7 + sy, 5, 3, '#94a3b8', bd);
      px(ctx, ix + (dir > 0 ? 1 : -3), iy - 6 + sy, '#e2e8f0', 3, 1);
      if (arcHit) {
        px(ctx, ix + dir * 4, iy - 6 + sy, '#f8fafc', 2, 1);
        px(ctx, ix + dir * 5, iy - 4 + sy, '#cbd5e1', 1, 2);
      }
    } else if (job === 'artisan') {
      // 光学晶镜校验镜 / 吹管
      const sy = Math.round(swing * 3);
      px(ctx, ix - 1, iy - 5 + sy, bd, 2, 9);
      px(ctx, ix, iy - 4 + sy, '#64748b', 1, 7);
      drawOutlinedRect(ctx, ix - 2, iy - 8 + sy, 5, 5, '#38bdf8', bd);
      px(ctx, ix - 1, iy - 7 + sy, '#e0f2fe', 2, 2);
      if (arcHit) {
        px(ctx, ix + dir * 3, iy - 9 + sy, '#ffffff', 1, 3);
        px(ctx, ix + dir * 2, iy - 8 + sy, '#bae6fd', 3, 1);
      }
    } else if (job === 'iron_miner' || job === 'coal_miner') {
      // 熟铁重鹤嘴镐（煤矿工另附微亮头灯）+ 挥镐敲击弧线
      const sy = Math.round(swing * 6);
      px(ctx, ix - 1, iy - 7 + sy, bd, 3, 10);
      px(ctx, ix, iy - 6 + sy, isOcean ? '#94a3b8' : '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#cbd5e1', bd);
      px(ctx, ix - 2, iy - 8 + sy, '#f8fafc', 5, 1);
      if (arcHit) {
        const ax = ix + dir * 4;
        px(ctx, ax, iy - 10 + sy, '#ffffff', 2, 1);
        px(ctx, ax + dir, iy - 8 + sy, isOcean ? '#67e8f9' : '#fef08a', 1, 3);
      }
      if (job === 'coal_miner') {
        px(ctx, Math.round(x + dir * 2), Math.round(y - 11), isOcean ? '#67e8f9' : '#fef08a', 2, 2);
      }
    } else if (job === 'farmer') {
      // 熟铁镰锄 / 耐蚀藻耙
      const sy = Math.round(swing * 4);
      px(ctx, ix - 1, iy - 5 + sy, bd, 2, 10);
      px(ctx, ix, iy - 4 + sy, isOcean ? '#67e8f9' : '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy + 3 + sy, 4, 2, '#cbd5e1', bd);
      if (arcHit) {
        px(ctx, ix + dir * 4, iy + 2 + sy, isOcean ? '#99f6e4' : '#fef08a', 2, 1);
      }
    } else if (job === 'lumberjack') {
      // 精钢伐斧 / 切藻钢刃
      const sy = Math.round(swing * 5);
      px(ctx, ix - 1, iy - 6 + sy, bd, 3, 9);
      px(ctx, ix, iy - 5 + sy, isOcean ? '#94a3b8' : '#78350f', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 4, '#cbd5e1', bd);
      px(ctx, ix + (dir > 0 ? 2 : -4), iy - 6 + sy, '#f8fafc', 2, 2);
      if (arcHit) {
        px(ctx, ix + dir * 5, iy - 8 + sy, '#ffffff', 1, 3);
        px(ctx, ix + dir * 4, iy - 5 + sy, isOcean ? '#67e8f9' : '#e2e8f0', 2, 1);
      }
    } else if (job === 'soldier') {
      // 铁甲重戟 + 精钢塔盾 / 深海钢戟
      const thrust = Math.round(Math.max(0, swing) * 4);
      const sx = ix + dir * thrust;
      px(ctx, sx - 1, iy - 14, bd, 3, 19);
      px(ctx, sx, iy - 13, isOcean ? '#38bdf8' : '#64748b', 1, 17);
      drawOutlinedRect(ctx, sx - 2, iy - 17, 4, 5, '#cbd5e1', bd);
      px(ctx, sx - 1, iy - 16, '#ffffff', 2, 2);
      drawOutlinedRect(ctx, ix - dir * 5, iy - 5, 5, 7, isOcean ? '#0e7490' : '#475569', bd);
      px(ctx, ix - dir * 5 + 1, iy - 4, isOcean ? '#67e8f9' : '#facc15', 3, 2);
      if (arcHit) {
        px(ctx, sx + dir * 2, iy - 16, '#ffffff', 2, 1);
        px(ctx, sx + dir * 3, iy - 14, isOcean ? '#67e8f9' : '#fde047', 1, 2);
      }
    } else if (job === 'scholar') {
      // 科学卷轴 + 黄铜星仪晶镜（含翻卷微弧）
      const bob = Math.round(swing * 1.5);
      drawOutlinedRect(ctx, ix - 2, iy - 5 + bob, 5, 6, isOcean ? '#0e7490' : '#fef3c7', bd);
      px(ctx, ix - 1, iy - 4 + bob, isOcean ? '#bae6fd' : '#0f766e', 3, 1);
      px(ctx, ix - 1, iy - 2 + bob, isOcean ? '#bae6fd' : '#0f766e', 3, 1);
      px(ctx, ix + dir * 2, iy - 6 + bob, '#facc15', 2, 2);
    } else if (job === 'banker') {
      // 帝国铸币秤匣
      drawOutlinedRect(ctx, ix - 2, iy - 3, 5, 4, '#eab308', bd);
      px(ctx, ix - 1, iy - 2, '#fef08a', 3, 2);
    }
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
        ctx.fillStyle = '#0f172a';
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
        ? -stepWave * (isSub ? 2.2 : 1.5)
        : Math.sin(t * 2.3 + v.seed) * (isSub ? 0.55 : 0.35);
      drawY += hop;
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.30), isSub ? 3 : 2);
    }

    if (opts.isHovered) {
      ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
      ctx.lineWidth = 1;
      ctx.strokeRect(Math.round(drawX - size * 0.5) - 0.5, Math.round(drawY - size * 0.5) - 0.5, Math.round(size) + 1, Math.round(size) + 1);
    }

    if (spImg) {
      if (loco === 'swim') {
        drawSwimmingSpritePx(ctx, spImg, drawX, drawY, size, size, t + v.seed, 5.2, isSub ? 1.3 : 0.9, v.flipX);
      } else if (loco === 'sessile') {
        drawSwayingSpritePx(ctx, spImg, drawX, drawY, size, size, t, v.seed, v.flipX);
      } else if (loco === 'walk' && isMoving) {
        // 柔和 2.5D 步行挤压与拉伸（squash-and-stretch）
        const sq = Math.sin(v.phase * 2) * 0.08;
        drawCrispSpritePx(ctx, spImg, drawX, drawY, size, size, v.flipX, 1, 1 - sq, 1 + sq);
      } else {
        drawCrispSpritePx(ctx, spImg, drawX, drawY, size, size, v.flipX);
      }
    } else {
      const r = Math.max(3, Math.round(size * 0.25));
      drawOutlinedRect(ctx, drawX - r, drawY - r, r * 2, r * 2 + 2, '#0f766e', '#0f172a');
    }

    if (v.carry) {
      const bx = drawX + (v.flipX ? -Math.round(size * 0.36) : Math.round(size * 0.36));
      const by = drawY + Math.round(size * 0.08);
      drawVillagerBundle(ctx, bx, by, v.carry, isOcean);
    }

    const glow = clamp01(typeof opts.lanternGlow === 'number' ? opts.lanternGlow : 0);
    if (isSub && opts.showTool) {
      drawVillagerTool(ctx, drawX, drawY, v.job, v.workPhase, v.flipX, isOcean);
    } else if (glow > 0.28) {
      // 隆冬手提暖灯（陆地） / 深海寒流生物提灯（海洋）
      const ox = Math.round(drawX + (v.flipX ? -Math.round(size * 0.38) : Math.round(size * 0.38)));
      const oy = Math.round(drawY - 2);
      px(ctx, ox - 1, oy - 1, isOcean ? '#0a161d' : '#1e293b', 4, 4);
      px(ctx, ox, oy, isOcean ? '#bae6fd' : '#fef08a', 2, 2);
      drawBayerPixelLight(ctx, ox, oy, isSub ? 9 : 6,
        isOcean ? 'rgba(56, 189, 248, 0.44)' : 'rgba(251, 191, 36, 0.44)', 0.28 + glow * 0.16);
    }

    // 鲜活微型像素表情气泡（灵感星 / 铸币金光 / 精密齿轮 / 高士气暖心 / 交谈气泡）
    if (isSub && v.chatTimer > 0) {
      const bx = Math.round(drawX + 7);
      const by = Math.round(drawY - size * 0.55 - 6);
      const bd = isOcean ? '#0a161d' : '#0f172a';
      if (v.job === 'scholar') {
        px(ctx, bx, by - 2, bd, 3, 7);
        px(ctx, bx - 2, by, bd, 7, 3);
        px(ctx, bx + 1, by - 1, isOcean ? '#67e8f9' : '#7dd3fc', 1, 5);
        px(ctx, bx - 1, by + 1, isOcean ? '#67e8f9' : '#7dd3fc', 5, 1);
      } else if (v.job === 'banker') {
        drawOutlinedRect(ctx, bx - 2, by - 2, 5, 5, '#eab308', bd);
        px(ctx, bx - 1, by - 1, '#fef08a', 2, 2);
      } else if (v.job === 'furnace_op' || v.job === 'artisan' || v.job === 'cement_worker') {
        // 微型齿轮像素徽
        px(ctx, bx - 2, by - 2, bd, 5, 5);
        px(ctx, bx - 1, by - 2, '#94a3b8', 3, 5);
        px(ctx, bx - 2, by - 1, '#94a3b8', 5, 3);
        px(ctx, bx, by, isOcean ? '#38bdf8' : '#fbbf24', 1, 1);
      } else if ((opts.morale || 100) >= 105 && ((v.seed * 10) % 1) > 0.42) {
        // 高士气温暖像素小红心
        px(ctx, bx - 2, by - 2, bd, 5, 4);
        px(ctx, bx - 2, by - 1, '#f43f5e', 2, 2);
        px(ctx, bx + 1, by - 1, '#f43f5e', 2, 2);
        px(ctx, bx - 1, by, '#fb7185', 3, 2);
        px(ctx, bx, by + 2, '#f43f5e', 1, 1);
      } else {
        drawOutlinedRect(ctx, bx - 4, by - 3, 9, 6, isOcean ? '#f0f9ff' : '#f8fafc', bd);
        const dotC = isOcean ? '#0e7490' : '#334155';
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

    const activeZones = ['steelworks', 'estate', 'academy', 'citadel'].filter(z => isZoneOpen(z, state));
    const routes = activeZones.length ? activeZones : ['steelworks'];
    const bundleMap = { steelworks: 'steel', estate: 'grain', academy: 'scroll', citadel: 'cargo' };

    while (overviewVillagers.length < pop) {
      const idx = overviewVillagers.length;
      const rz = routes[idx % routes.length];
      const pts = layout.roads[rz] || [[208, 118], [98, 66]];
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
        carry: goingBack ? (bundleMap[rz] || 'steel') : null,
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
    if (isZoneOpen('estate', state)) sessileAnchors.push([104, 162], [84, 178], [164, 148]);
    if (isZoneOpen('academy', state)) sessileAnchors.push([326, 68], [352, 74], [262, 98]);
    if (isZoneOpen('citadel', state)) sessileAnchors.push([308, 162], [336, 172], [256, 138]);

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
        v.x = resetPts[0][0] + (Math.random() - 0.5) * 14;
        v.y = resetPts[0][1] + (Math.random() - 0.5) * 10;
        v.carry = null;
      }
      const pts = layout.roads[v.routeZone] || [[208, 118], [98, 66]];
      const target = pts[Math.max(0, Math.min(pts.length - 1, v.wpIdx))];
      const tx = target[0] + Math.sin(v.seed * 4) * 5;
      const ty = target[1] + Math.cos(v.seed * 3) * 4;
      const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);

      if (d <= 2.5) {
        v.wpIdx += v.dir;
        if (v.wpIdx >= pts.length) {
          v.wpIdx = pts.length - 2; v.dir = -1;
          v.carry = bundleMap[v.routeZone] || 'steel';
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
              color: '#cbd5e1', size: 1, shape: 'pixel', age: 0, life: 0.30
            });
          } else if (loco === 'swim') {
            fxParticles.push({
              zone: 'overview', x: v.x, y: v.y, vx: 0, vy: -10, grav: 0,
              color: '#bae6fd', size: 1, shape: 'bubble', age: 0, life: 0.52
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

    if (zoneId === 'capital') {
      const bankN = Math.min(2, (j.banker || 0) || ((b.imperial_mint || 0) > 0 ? 1 : 0));
      for (let i = 0; i < bankN; i++) list.push({ job: 'banker', role: 'mint' });
      const schN = Math.min(2, (j.scholar || 0) || ((b.printing_hall || 0) > 0 ? 1 : 0));
      for (let i = 0; i < schN; i++) list.push({ job: 'scholar', role: 'printing' });
      if ((b.steam_boiler || 0) > 0) list.push({ job: 'furnace_op', role: 'boiler' });
      const solN = Math.min(2, j.soldier || 0);
      for (let i = 0; i < solN; i++) list.push({ job: 'soldier', role: 'patrol' });
      if (list.length < 2 && pop > 0) {
        const fill = Math.min(2, pop) - list.length;
        for (let i = 0; i < fill; i++) list.push({ job: 'farmer', role: 'plaza' });
      }
    } else if (zoneId === 'steelworks') {
      const fopN = Math.min(2, (j.furnace_op || 0) || ((b.blast_furnace || 0) > 0 ? 1 : 0));
      for (let i = 0; i < fopN; i++) list.push({ job: 'furnace_op', role: 'furnace' });
      const cemN = Math.min(2, (j.cement_worker || 0) || ((b.cement_mill || 0) > 0 ? 1 : 0));
      for (let i = 0; i < cemN; i++) list.push({ job: 'cement_worker', role: 'cement' });
      const artN = Math.min(2, (j.artisan || 0) || ((b.glass_foundry || 0) > 0 ? 1 : 0));
      for (let i = 0; i < artN; i++) list.push({ job: 'artisan', role: 'glass' });
      const imN = Math.min(2, (j.iron_miner || 0) || (pop > 0 ? 1 : 0));
      for (let i = 0; i < imN; i++) list.push({ job: 'iron_miner', role: 'iron_vein' });
      const cmN = Math.min(2, (j.coal_miner || 0) || ((b.coal_mine || 0) > 0 ? 1 : 0));
      for (let i = 0; i < cmN; i++) list.push({ job: 'coal_miner', role: 'coal_vein' });
    } else if (zoneId === 'academy') {
      const schN = Math.min(4, Math.max(pop > 0 ? 2 : 0, j.scholar || 0));
      for (let i = 0; i < schN; i++) {
        const role = i === 0 ? 'academy' : (i === 1 ? 'observatory' : (i === 2 ? 'printing' : 'gears'));
        list.push({ job: 'scholar', role });
      }
      const artN = Math.min(2, (j.artisan || 0) || ((b.printing_hall || 0) > 0 ? 1 : 0));
      for (let i = 0; i < artN; i++) list.push({ job: 'artisan', role: 'gears' });
    } else if (zoneId === 'estate') {
      const activePlots = getEstateActivePlots(state);
      const hasSilo = (b.iron_silo || 0) > 0;
      const n = Math.min(6, Math.max(activePlots > 0 && pop > 0 ? 1 : 0, j.farmer || 0));
      for (let i = 0; i < n; i++) {
        list.push({ job: 'farmer', role: (hasSilo && i % 3 === 2) ? 'haul' : (i % 2 === 0 ? 'plow' : 'mill') });
      }
    } else if (zoneId === 'citadel') {
      const solN = Math.min(3, (j.soldier || 0) || ((b.iron_fortress || 0) > 0 ? 1 : 0));
      for (let i = 0; i < solN; i++) list.push({ job: 'soldier', role: i === 2 ? 'province' : 'drill' });
      const lumN = Math.min(2, (j.lumberjack || 0) || ((b.grand_port || 0) > 0 ? 1 : 0));
      for (let i = 0; i < lumN; i++) list.push({ job: 'lumberjack', role: 'port' });
      const bankN = Math.min(2, (j.banker || 0) || ((b.grand_port || 0) > 0 ? 1 : 0));
      for (let i = 0; i < bankN; i++) list.push({ job: 'banker', role: 'province' });
    }
    return list;
  }

  function makeSubVillager(zoneId, spec, idx, isOcean) {
    let x = 208, y = 132;
    if (zoneId === 'capital') {
      const L = getSubLayout('capital', isOcean);
      if (spec.role === 'mint') { x = L.mintPos[0] - 26; y = L.mintPos[1] + 8; }
      else if (spec.role === 'printing') { x = L.printingPos[0] - 26; y = L.printingPos[1] + 6; }
      else if (spec.role === 'boiler') { x = L.boilerPos[0] + 28; y = L.boilerPos[1] + 4; }
      else if (spec.role === 'patrol') { const pt = L.guardPatrol[idx % L.guardPatrol.length]; x = pt[0]; y = pt[1]; }
      else {
        const ang = idx * 1.8 + 0.6;
        x = L.centerPos[0] + Math.cos(ang) * 34;
        y = L.centerPos[1] + Math.sin(ang) * 20;
      }
    } else if (zoneId === 'steelworks') {
      const L = getSubLayout('steelworks', isOcean);
      if (spec.role === 'furnace') { x = L.furnacePos[0] + (idx % 2 === 0 ? -24 : 26); y = L.furnacePos[1] + 10; }
      else if (spec.role === 'cement') { x = L.cementPos[0] + 24; y = L.cementPos[1] + 12; }
      else if (spec.role === 'glass') { x = L.glassPos[0] - 26; y = L.glassPos[1] + 12; }
      else if (spec.role === 'iron_vein') { x = L.ironVein.x + 14 + (idx % 2) * 14; y = 96 + (idx % 2) * 6; }
      else if (spec.role === 'coal_vein') { x = L.coalVein.x - 10 + (idx % 2) * 16; y = 96 + (idx % 2) * 6; }
      else { x = 210; y = 160; }
    } else if (zoneId === 'academy') {
      const L = getSubLayout('academy', isOcean);
      if (spec.role === 'academy') { x = L.academyPos[0] + (isOcean ? 26 : 0); y = L.academyPos[1] + 18; }
      else if (spec.role === 'observatory') { x = L.observatoryPos[0] - 24; y = L.observatoryPos[1] + 14; }
      else if (spec.role === 'printing') { x = L.printingPos[0] + 28; y = L.printingPos[1] + 4; }
      else { x = L.gearsPos[0] - 26; y = L.gearsPos[1] + 4; }
    } else if (zoneId === 'estate') {
      const L = getSubLayout('estate', isOcean);
      const p = L.cropPlots[idx % L.cropPlots.length];
      x = spec.role === 'haul' ? 148 : p.cx;
      y = 114 + (idx % 2 === 0 ? -4 : 6);
    } else if (zoneId === 'citadel') {
      const L = getSubLayout('citadel', isOcean);
      if (spec.role === 'drill') { x = L.fortressPos[0] + 64 + (idx % 2) * 16; y = L.fortressPos[1] + 28; }
      else if (spec.role === 'port') { x = L.portPos[0] + 34; y = L.portPos[1] + 4; }
      else { x = L.provincePos[0] - 34; y = L.provincePos[1] - 18; }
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
      v.workPhase += dt * (v.job === 'furnace_op' || v.job === 'iron_miner' || v.job === 'coal_miner' ? 7.0 : 5.6);
      const curSin = Math.sin(v.workPhase);
      const struck = prevSin < 0.7 && curSin >= 0.7;

      if (raidHere && v.job === 'soldier') {
        const L = getSubLayout(zoneId, isOcean);
        const rp = L.raidPos || [240, 150];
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

      if (zoneId === 'capital') {
        const L = getSubLayout('capital', isOcean);
        if (v.role === 'mint') {
          v.flipX = v.x > L.mintPos[0];
          v.taskText = isOcean ? '核验合金铭币账册' : '核算帝国铸币税账';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 3; v.chatTimer = 1.6; }
        } else if (v.role === 'printing') {
          v.flipX = v.x > L.printingPos[0];
          v.taskText = isOcean ? '校对声纹晶板典籍' : '排版印制帝国期刊';
          if (v.stateTimer <= 0) { v.stateTimer = 4.2 + Math.random() * 3; v.chatTimer = 1.6; }
        } else if (v.role === 'boiler') {
          v.flipX = v.x > L.boilerPos[0];
          v.taskText = isOcean ? '巡检热泉压气动力阀' : '巡检高压蒸汽飞轮';
        } else if (v.role === 'patrol') {
          const pt = L.guardPatrol[Math.floor((t * 0.35 + i) % L.guardPatrol.length)];
          v.taskText = isOcean ? '持钢戟巡卫裂谷帝都' : '持重戟巡守帝国大道';
          if (loco !== 'sessile') {
            const dx = pt[0] - v.x, dy = pt[1] - v.y, d = Math.hypot(dx, dy);
            if (d > 2) { v.x += (dx / d) * 20 * dt; v.y += (dy / d) * 20 * dt; v.flipX = dx < 0; v.phase += dt * 7; }
          }
        } else {
          v.flipX = v.x > L.centerPos[0];
          v.taskText = isOcean ? '往来裂谷帝都中枢' : '漫步帝国中枢广场';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 4; v.chatTimer = 1.6; }
        }
      } else if (zoneId === 'steelworks') {
        const L = getSubLayout('steelworks', isOcean);
        if (v.role === 'furnace') {
          v.flipX = v.x > L.furnacePos[0];
          v.taskText = isOcean ? '调控双轴热泉高炉炼钢' : '鼓风淬炼帝国精钢';
          if (struck) {
            spawnFxBurst('steelworks', L.furnacePos[0] + (Math.random() - 0.5) * 10, L.furnacePos[1] - 12,
              isOcean ? ['#38bdf8', '#fef9c3', '#67e8f9'] : ['#fef08a', '#fb923c', '#ffffff'],
              3, { spdMin: 16, spdSpan: 24, vyBias: -24, life: 0.34 });
          }
        } else if (v.role === 'cement') {
          v.flipX = v.x > L.cementPos[0];
          v.taskText = isOcean ? '压合海底火山灰水泥' : '搅炼灰浆水泥建材';
          if (struck) {
            spawnFxBurst('steelworks', L.cementPos[0], L.cementPos[1] - 10, ['#e2e8f0', '#94a3b8'], 2, { spdMin: 10, spdSpan: 14, vyBias: -14, life: 0.34 });
          }
        } else if (v.role === 'glass') {
          v.flipX = v.x > L.glassPos[0];
          v.taskText = isOcean ? '熔铸耐压热泉晶镜' : '吹制高纯光学玻璃';
          if (struck) {
            spawnFxBurst('steelworks', L.glassPos[0], L.glassPos[1] - 12, ['#7dd3fc', '#e0f2fe', '#ffffff'], 3, { shape: 'star', spdMin: 10, spdSpan: 16, vyBias: -16, life: 0.42 });
          }
        } else if (v.role === 'iron_vein' || v.role === 'coal_vein') {
          const vein = v.role === 'coal_vein' ? L.coalVein : L.ironVein;
          v.flipX = v.x > vein.x;
          v.taskText = v.role === 'coal_vein'
            ? (isOcean ? '深采热泉硫碳矿带' : '深掘高热煤炭矿层')
            : (isOcean ? '开采裂谷富铁矿砂' : '挥镐开采赤铁矿脉');
          if (struck) {
            const cols = v.role === 'coal_vein' ? (isOcean ? ['#38bdf8', '#67e8f9'] : ['#94a3b8', '#475569']) : ['#fb923c', '#fed7aa', '#fef08a'];
            spawnFxBurst('steelworks', vein.x + (Math.random() - 0.5) * 14, vein.y + 16, cols, 3, { spdMin: 14, spdSpan: 20, vyBias: -18, life: 0.34 });
          }
        }
      } else if (zoneId === 'academy') {
        const L = getSubLayout('academy', isOcean);
        if (v.role === 'observatory') {
          v.flipX = v.x > L.observatoryPos[0];
          v.taskText = isOcean ? '校准晶镜观潮声呐' : '校准大型折射星仪';
          if (v.stateTimer <= 0) {
            v.stateTimer = 4.0 + Math.random() * 3;
            v.chatTimer = 1.6;
            spawnFxBurst('academy', v.x, v.y - 16, ['#7dd3fc', '#fef08a'], 3, { shape: 'star', spdMin: 8, spdSpan: 12, vyBias: -14, grav: 0, life: 0.60 });
          }
        } else if (v.role === 'printing') {
          v.flipX = v.x > L.printingPos[0];
          v.taskText = isOcean ? '铭刻学术声纹晶板' : '刊印学院工程期刊';
        } else if (v.role === 'gears') {
          v.flipX = v.x > L.gearsPos[0];
          v.taskText = isOcean ? '调试潮汐精密仪枢' : '打磨精密星仪齿轮';
        } else {
          v.taskText = isOcean ? '在深海博物院格物论辩' : '在帝国学院格物论辩';
          if (loco !== 'sessile') {
            const pxX = L.centerPos[0] + Math.cos(t * 0.55 + v.seed) * 28;
            const pyY = L.centerPos[1] + Math.sin(t * 0.55 + v.seed) * 16;
            const k = 1 - Math.exp(-dt * 4.0);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k; v.y += (pyY - v.y) * k; v.phase += dt * 5;
          }
          if (v.stateTimer <= 0) {
            v.stateTimer = 4.2 + Math.random() * 3;
            v.chatTimer = 1.7;
            spawnFxBurst('academy', v.x, v.y - 16, ['#bae6fd', '#fef08a'], 3, { shape: 'star', spdMin: 8, spdSpan: 12, vyBias: -14, grav: 0, life: 0.62 });
          }
        }
      } else if (zoneId === 'estate') {
        const L = getSubLayout('estate', isOcean);
        const activePlotCount = Math.max(1, getEstateActivePlots(state));
        const plot = L.cropPlots[i % activePlotCount];
        if (v.role === 'haul' && loco !== 'sessile') {
          const toSilo = v.carry != null;
          const tx = toSilo ? L.siloPad.steps[0] : plot.cx;
          const ty = toSilo ? L.siloPad.steps[1] : 114;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = toSilo
            ? (isOcean ? '运送藻贝入钢骨保鲜仓' : '运送新粮入铁箍粮仓')
            : (isOcean ? '巡园采收轮作藻贝' : '巡田收割丰收粮产');
          if (d < 3.5) v.carry = toSilo ? null : 'grain';
          else { v.x += (dx / d) * 24 * dt; v.y += (dy / d) * 24 * dt; v.flipX = dx < 0; v.phase += dt * 8; }
        } else {
          const targetX = plot.cx + (i % 2 === 0 ? -12 : 12);
          const targetY = plot.row === 0 ? 105 : 122;
          if (loco !== 'sessile') {
            const dx = targetX - v.x, dy = targetY - v.y, d = Math.hypot(dx, dy);
            if (d > 2) { v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt; v.flipX = dx < 0; v.phase += dt * 7; }
            else v.flipX = v.x > plot.cx;
          }
          v.taskText = v.role === 'mill'
            ? (isOcean ? '调控潮汐轮机与流道' : '巡检水车磨坊与田渠')
            : (isOcean ? '熟铁耕耙翻培藻园' : '重型铁犁深耕庄园');
          if (struck) {
            spawnFxBurst('estate', plot.cx + (Math.random() - 0.5) * 14, plot.cy,
              v.role === 'mill' ? ['#38bdf8', '#bae6fd'] : (isOcean ? ['#5eead4', '#99f6e4'] : ['#d97706', '#fef08a']),
              2, { spdMin: 8, spdSpan: 14, vyBias: -14, life: 0.34 });
          }
        }
      } else if (zoneId === 'citadel') {
        const L = getSubLayout('citadel', isOcean);
        if (v.role === 'port') {
          v.flipX = v.x > L.portPos[0];
          v.taskText = isOcean ? '调度深海重钢货运艇' : '装卸帝国大港远洋货轮';
        } else if (v.role === 'province') {
          v.flipX = v.x > L.provincePos[0];
          v.taskText = isOcean ? '巡查三海省通商干道' : '经略三行省帝国驰道';
          if (v.stateTimer <= 0) { v.stateTimer = 4.5 + Math.random() * 3; v.chatTimer = 1.6; }
        } else {
          v.taskText = isOcean ? '操练钢甲卫团重戟方阵' : '演练铁甲军团钢铁方阵';
          if (loco !== 'sessile') {
            const pxX = L.fortressPos[0] + 74 + Math.sin(t * 0.9 + v.seed) * 18;
            const pyY = L.fortressPos[1] + 34 + Math.cos(t * 0.7 + v.seed) * 8;
            const k = 1 - Math.exp(-dt * 4.2);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k; v.y += (pyY - v.y) * k; v.phase += dt * 7;
          }
        }
      }
    }
  }

  // =========================================================================
  // 7. 后台动态模拟（庄园成熟与害虫、大港铁舰航行、交互闪光衰减）
  // =========================================================================
  function samplePolyline(pts, u) {
    if (!pts || pts.length < 2) return { x: 148, y: 204, dx: 1, dy: 0 };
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

    sceneSim.millFlash = Math.max(0, sceneSim.millFlash - dt);
    sceneSim.siloFlash = Math.max(0, sceneSim.siloFlash - dt);
    sceneSim.wonderPulse = Math.max(0, sceneSim.wonderPulse - dt);
    sceneSim.mintFlash = Math.max(0, sceneSim.mintFlash - dt);
    sceneSim.pressFlash = Math.max(0, sceneSim.pressFlash - dt);
    sceneSim.furnaceFlare = Math.max(0, sceneSim.furnaceFlare - dt);
    sceneSim.cementFlash = Math.max(0, sceneSim.cementFlash - dt);
    sceneSim.oreFlash = Math.max(0, sceneSim.oreFlash - dt);
    sceneSim.obsFlash = Math.max(0, sceneSim.obsFlash - dt);
    sceneSim.academyFlash = Math.max(0, sceneSim.academyFlash - dt);
    sceneSim.drillFlash = Math.max(0, sceneSim.drillFlash - dt);
    sceneSim.portFlash = Math.max(0, sceneSim.portFlash - dt);
    sceneSim.provinceFlash = Math.max(0, sceneSim.provinceFlash - dt);
    sceneSim.raidHitFlash = Math.max(0, sceneSim.raidHitFlash - dt);

    // 1. 庄园 6 块作物生长
    const activePlots = getEstateActivePlots(state);
    const millMult = (state && state.millBoostTimer > 0 ? 1.55 : 1.0) * (1 + (b.mechanized_farm || 0) * 0.14);
    const seasonSpeed = season.id === 'winter' ? 0.55 : (season.id === 'autumn' ? 1.25 : 1.0);
    for (let i = 0; i < sceneSim.farmPlots.length; i++) {
      const ps = sceneSim.farmPlots[i];
      ps.harvestFlash = Math.max(0, ps.harvestFlash - dt);
      if (i < activePlots && ps.growth < 1) {
        ps.growth = Math.min(1, ps.growth + dt * 0.044 * millMult * seasonSpeed);
      }
    }

    // 2. 庄园害虫 / 噬藻海胆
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

    // 3. 帝国大港铁首巨舰 / 重钢潜水货艇沿航道巡航与靠泊
    const cL = getSubLayout('citadel', isOcean);
    for (let i = 0; i < sceneSim.ships.length; i++) {
      const sh = sceneSim.ships[i];
      sh.boost = Math.max(0, sh.boost - dt);
      if (sh.pause > 0) {
        sh.pause = Math.max(0, sh.pause - dt);
      } else {
        const spd = (0.055 + (sh.boost > 0 ? 0.11 : 0)) * (i === 0 ? 1.0 : 0.86);
        const prevU = sh.u;
        sh.u += sh.dir * spd * dt;
        if ((prevU < 0.44 && sh.u >= 0.44) || (prevU > 0.48 && sh.u <= 0.48)) {
          sh.pause = 2.4;
        }
        if (sh.u >= 0.96) { sh.u = 0.96; sh.dir = -1; }
        else if (sh.u <= 0.04) { sh.u = 0.04; sh.dir = 1; }
      }
      const pos = samplePolyline(cL.shipPath, sh.u);
      sh.x = pos.x;
      sh.y = pos.y + (i === 1 ? 6 : 0);
      sh.flipX = (pos.dx * sh.dir) < 0;
    }

    // 4. 帝国驰道商车 / 深海洋流货队往返穿梭
    for (let i = 0; i < sceneSim.convoys.length; i++) {
      const c = sceneSim.convoys[i];
      c.u += c.dir * c.speed * dt;
      if (c.u >= 0.94) { c.u = 0.94; c.dir = -1; }
      else if (c.u <= 0.06) { c.u = 0.06; c.dir = 1; }
    }

    // 5. 环境生态精灵（陆地飞鸟 / 深海鱼群与发光水母）平缓漫游
    for (let i = 0; i < sceneSim.wildlife.length; i++) {
      const a = sceneSim.wildlife[i];
      a.x += a.vx * dt;
      if (a.vx > 0 && a.x > WORLD_W + 24) {
        a.x = -24;
        a.baseY = a.kind === 'bird' ? (22 + ((i * 19 + Math.floor(t * 7)) % 36)) : (42 + ((i * 31 + Math.floor(t * 9)) % 116));
      } else if (a.vx < 0 && a.x < -24) {
        a.x = WORLD_W + 24;
        a.baseY = a.kind === 'bird' ? (22 + ((i * 17 + Math.floor(t * 7)) % 36)) : (42 + ((i * 29 + Math.floor(t * 9)) % 116));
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
    if (zoneId === 'estate') {
      const activeN = getEstateActivePlots(state);
      if (activeN <= 0) return null;
      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activeN) {
        return { text: isOcean ? '🟣 清除噬藻海胆' : '🐛 庄园除害', tone: 'warn' };
      }
      if (sceneSim.farmPlots.slice(0, activeN).some(p => p.growth >= 0.85)) {
        return { text: isOcean ? '✨ 藻园可收' : '✨ 庄园熟收', tone: 'gold' };
      }
    } else if (zoneId === 'citadel') {
      if (viewData && viewData.unified) {
        return { text: isOcean ? '👑 诸海一统' : '👑 帝国一统', tone: 'gold' };
      }
      if ((viewData && viewData.tradeCount > 0) || (state && state.buildings && state.buildings.grand_port > 0)) {
        return { text: isOcean ? '⚓ 货艇靠泊' : '⚓ 货轮抵港', tone: 'teal' };
      }
    } else if (zoneId === 'steelworks') {
      const f = (viewData && viewData.furnace) || (state && state.furnace) || {};
      if ((f.activeSteelSlots || f.steelModeSlots || 0) > 0) {
        return { text: isOcean ? '⚡ 合金钢满炉' : '🔥 精钢高炉旺', tone: 'warn' };
      }
    } else if (zoneId === 'academy') {
      if (isAcademyPowered(state, viewData)) {
        return { text: isOcean ? '🔭 潮汐星仪亮' : '🔭 机械星仪启', tone: 'teal' };
      }
    }
    return null;
  }

  // =========================================================================
  // 8. 总览视图渲染（Overview — 全手绘精灵建筑 + 四阶奇观 + 帝国舰船/商车 + 连续四季明灯）
  // =========================================================================
  function renderOverview(ctx, dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const layout = getOverviewLayout(profile);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const sw = computeSeasonWeights(viewData);
    const lanternGlow = sw.lanternGlow;
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const Z = layout.zones;
    const raid = viewData && viewData.raid;
    const hasRaid = !!(raid && raid.phase !== 'none');
    const unified = !!(viewData && viewData.unified) || !!(state && state.unified);
    const fur = (viewData && viewData.furnace) || (state && state.furnace) || {};
    const steelActive = (fur.activeSteelSlots || fur.steelModeSlots || 0) > 0;
    const acadPowered = isAcademyPowered(state, viewData);
    const millPowerSlots = (state && state.power && state.power.millPowerSlots) || 0;

    // 1. 庄园微光 & 中央热泉微光
    if (isZoneOpen('estate', state) && getEstateActivePlots(state) > 0) {
      const fb = Z.estate.fieldBounds;
      for (let k = 0; k < 10; k++) {
        const fx = fb[0] + 12 + (k * 13) % (fb[2] - fb[0] - 20);
        const fy = fb[1] + 10 + (k * 19) % (fb[3] - fb[1] - 18);
        const sway = Math.round(Math.sin(t * 2.8 + k * 1.4) * 1.2);
        if (isOcean) {
          px(ctx, fx + sway, fy - 2, '#5eead4', 1, 3);
          if (k % 3 === 0) px(ctx, fx, fy - 4 - Math.round((t * 8 + k * 3) % 6), '#bae6fd', 1, 1);
        } else {
          px(ctx, fx + sway, fy - 2, '#eab308', 2, 2);
          px(ctx, fx + sway, fy - 3, '#fef08a', 1, 1);
        }
      }
    }

    if (isOcean && layout.ventPos) {
      const hasPlaza = computeZoneProgression('overview', state).flags.capital;
      drawCapitalCenterpiece(ctx, layout.ventPos[0], layout.ventPos[1], t, true, lanternGlow, hasPlaza, unified);
    }

    updateOverviewVillagers(dt, t, state, viewData);
    const loco = getSpeciesLocomotion(viewData.species, profile);
    if (loco === 'sessile') {
      for (const rz of ['steelworks', 'estate', 'academy', 'citadel']) {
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

    // 2a. 帝国王都中枢
    const cZ = Z.capital;
    if (techs.lighthouse_blueprint || ws >= 1) {
      pushEntity(cZ.wonderPos[1], () => drawIronWonder(ctx, cZ.wonderPos[0], cZ.wonderPos[1], ws, t, isOcean, lanternGlow, true, false));
    }
    if ((b.imperial_mint || 0) > 0) {
      pushEntity(cZ.mintPos[1], () => drawIronMintSprite(ctx, cZ.mintPos[0], cZ.mintPos[1], t, isOcean, lanternGlow, 0, 0.42));
    }
    if ((b.steam_boiler || 0) > 0) {
      pushEntity(cZ.boilerPos[1], () => drawIronBoilerSprite(ctx, cZ.boilerPos[0], cZ.boilerPos[1], t, isOcean, lanternGlow, true, 0.42));
    }
    if ((b.printing_hall || 0) > 0) {
      pushEntity(cZ.printingPos[1], () => drawIronPrintingSprite(ctx, cZ.printingPos[0], cZ.printingPos[1], t, isOcean, lanternGlow, (state && state.pressBoostTimer > 0), 0, 0.42));
    }
    if ((b.field_hospital || 0) > 0) {
      pushEntity(cZ.hospitalPos[1], () => drawIronHospitalSprite(ctx, cZ.hospitalPos[0], cZ.hospitalPos[1], t, isOcean, lanternGlow, 0.44));
    }

    const hSlots = cZ.houseSlots;
    const insulaN = Math.min(hSlots.length, b.grand_insula || 0);
    const houseN = Math.min(hSlots.length - insulaN, b.stone_townhouse || 0);
    for (let i = 0; i < insulaN; i++) {
      const [hx, hy] = hSlots[i];
      pushEntity(hy, () => drawIronHouseSprite(ctx, hx, hy, true, isOcean, lanternGlow, 0.40));
    }
    for (let i = 0; i < houseN; i++) {
      const [hx, hy] = hSlots[insulaN + i];
      pushEntity(hy, () => drawIronHouseSprite(ctx, hx, hy, false, isOcean, lanternGlow, 0.44));
    }

    // 2b. 钢铁工区
    const sZ = Z.steelworks;
    if ((b.iron_mine || 0) > 0) {
      pushEntity(sZ.ironMinePos[1], () => drawIronMineSprite(ctx, sZ.ironMinePos[0], sZ.ironMinePos[1], t, false, isOcean, lanternGlow, 0.42));
    }
    if ((b.coal_mine || 0) > 0) {
      pushEntity(sZ.coalMinePos[1], () => drawIronMineSprite(ctx, sZ.coalMinePos[0], sZ.coalMinePos[1], t, true, isOcean, lanternGlow, 0.42));
    }
    if ((b.blast_furnace || 0) > 0) {
      pushEntity(sZ.furnacePos[1], () => drawIronFurnaceSprite(ctx, sZ.furnacePos[0], sZ.furnacePos[1], t, isOcean, lanternGlow, steelActive, (state && state.furnaceBoostTimer > 0), 0, 0.46));
      pushEntity(sZ.steelPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', sZ.steelPos[0], sZ.steelPos[1], 0.44, { isOcean }));
    }
    if ((b.cement_mill || 0) > 0) {
      pushEntity(sZ.cementPos[1], () => drawIronCementSprite(ctx, sZ.cementPos[0], sZ.cementPos[1], t, isOcean, lanternGlow, 0, 0.42));
    }
    if ((b.glass_foundry || 0) > 0) {
      pushEntity(sZ.glassPos[1], () => drawIronGlassSprite(ctx, sZ.glassPos[0], sZ.glassPos[1], t, isOcean, lanternGlow, 0.42));
    }

    // 2c. 水车庄园 / 潮汐藻园
    if (isZoneOpen('estate', state)) {
      if ((b.iron_silo || 0) > 0) {
        pushEntity(Z.estate.siloPos[1], () => drawIronSiloSprite(ctx, Z.estate.siloPos[0], Z.estate.siloPos[1], isOcean, lanternGlow, 0, 0.46));
      }
      if ((b.watermill_estate || 0) > 0) {
        pushEntity(Z.estate.watermillPos[1], () => drawIronWatermillSprite(ctx, Z.estate.watermillPos[0], Z.estate.watermillPos[1], t, isOcean, lanternGlow, millPowerSlots, b.watermill_estate, 0, 0.44));
      }
    }

    // 2d. 帝国学院 / 深海博物院
    if (isZoneOpen('academy', state)) {
      if ((b.grand_academy || 0) > 0) {
        pushEntity(Z.academy.academyPos[1], () => drawIronAcademySprite(ctx, Z.academy.academyPos[0], Z.academy.academyPos[1], t, isOcean, lanternGlow, acadPowered, 0, 0.44));
      }
      if ((b.observatory || 0) > 0) {
        pushEntity(Z.academy.observatoryPos[1], () => drawIronObservatorySprite(ctx, Z.academy.observatoryPos[0], Z.academy.observatoryPos[1], t, isOcean, lanternGlow, acadPowered, (state && state.observeBoostTimer > 0), 0, 0.44));
      }
      if ((b.printing_hall || 0) > 0) {
        pushEntity(Z.academy.printingPos[1], () => drawIronPrintingSprite(ctx, Z.academy.printingPos[0], Z.academy.printingPos[1], t, isOcean, lanternGlow, (state && state.pressBoostTimer > 0), 0, 0.40, false, 'bld_i_ocean_house'));
      }
      if ((b.grand_academy || 0) > 0 || (b.observatory || 0) > 0) {
        pushEntity(Z.academy.gearsPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', Z.academy.gearsPos[0], Z.academy.gearsPos[1], 0.42, { isOcean }));
      }
    }

    // 2e. 铁壁要塞与大港 / 深海钢堡与总港 + 动态铁首巨舰/深海货艇
    if (isZoneOpen('citadel', state)) {
      if ((b.iron_fortress || 0) > 0) {
        pushEntity(Z.citadel.fortressPos[1], () => drawIronFortressSprite(ctx, Z.citadel.fortressPos[0], Z.citadel.fortressPos[1], t, isOcean, lanternGlow, (state && state.drillBoostTimer > 0), hasRaid && raid.zone === 'citadel', 0, 0.46));
      }
      if ((b.grand_port || 0) > 0) {
        pushEntity(Z.citadel.portPos[1], () => drawIronPortSprite(ctx, Z.citadel.portPos[0], Z.citadel.portPos[1], t, isOcean, lanternGlow, 0, 0.46));
      }
      const shipSample = samplePolyline(Z.citadel.shipPath, sceneSim.ships[0].u);
      pushEntity(shipSample.y + 4, () => {
        drawImperialShip(ctx, shipSample.x, shipSample.y, t, isOcean, lanternGlow, (shipSample.dx * sceneSim.ships[0].dir) < 0, 0.56, false);
      });
    }

    // 2e2. 帝国驰道商车（spr_caravan_cart） / 深海洋流货队（spr_ocean_convoy）
    if (isZoneOpen('citadel', state) && layout.roads.citadel) {
      const cv = sceneSim.convoys[0];
      const cp = samplePolyline(layout.roads.citadel, cv.u);
      pushEntity(cp.y + 3, () => drawConvoySprite(ctx, cp.x, cp.y, t, isOcean, lanternGlow, (cp.dx * cv.dir) < 0, 0.62));
    }
    if ((techs.imperial_roads || (b.blast_furnace || 0) > 0 || (b.grand_port || 0) > 0) && layout.roads.steelworks) {
      const cv = sceneSim.convoys[1];
      const cp = samplePolyline(layout.roads.steelworks, cv.u);
      pushEntity(cp.y + 3, () => drawConvoySprite(ctx, cp.x, cp.y, t, isOcean, lanternGlow, (cp.dx * cv.dir) < 0, 0.58));
    }

    // 2f. 总览 23 物种小人
    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      pushEntity(v.y + 6, () => {
        drawSpeciesVillager(ctx, v, 15, t, viewData.species, profile, {
          isMoving: true,
          lanternGlow,
          morale: viewData.morale
        });
      });
    }

    drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
    for (let i = 0; i < drawables.length; i++) drawables[i].draw();

    // 2g. 环境生态精灵（飞鸟群 / 深海珊瑚鱼与发光水母）
    drawAmbientWildlife(ctx, t, isOcean, sw, 'overview');

    // 3. 袭扰敌群（全精灵绘制，严守 OCEAN_SAFE_SPRITES）
    if (hasRaid) {
      const rz = Z[raid.zone] || Z.citadel;
      const rx = rz.x, ry = rz.y - 18;
      const raidKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
      const bounce = Math.sin(t * 7) * 2;
      drawBayerPixelLight(ctx, rx, ry, 22, 'rgba(244, 63, 94, 0.55)', 0.52);
      const drawn = drawTrackedSprite(ctx, raidKey, rx, ry + bounce, isOcean ? 24 : 22, isOcean ? 22 : 24, {
        isOcean, flipX: Math.sin(t * 3) < 0, shadow: true
      });
      if (!drawn) drawOutlinedRect(ctx, rx - 7, ry - 7 + bounce, 14, 14, '#be123c', '#0f172a');
    }

    // 4. 已开辟区域标牌 + 实时机会徽标（未开辟区域绝对零标牌、零脉冲！）
    for (const zid of ['capital', 'steelworks', 'estate', 'academy', 'citadel']) {
      if (!isZoneOpen(zid, state)) continue;
      const z = Z[zid];
      const isHov = hoveredTarget && hoveredTarget.kind === 'zone' && hoveredTarget.id === zid;
      const label = (DATA && DATA.getZoneDisplayName)
        ? DATA.getZoneDisplayName(zid, state, profile)
        : ((profile.zoneNames && profile.zoneNames[zid]) || z.label);

      if (isHov) {
        ctx.save();
        ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 2]);
        ctx.strokeRect(Math.round(z.x - 36) + 0.5, Math.round(z.y - 24) + 0.5, 72, 48);
        ctx.restore();
      }
      if (viewData.badgesVisible !== false || isHov) {
        drawPixelPill(ctx, z.badge[0], z.badge[1], label, {
          bg: isHov ? '#fef3c7' : '#f8fafc',
          border: isHov ? '#b45309' : (isOcean ? '#0284c7' : '#334155'),
          fg: isHov ? '#78350f' : '#0f172a'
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
              ? { bg: '#f0f9ff', border: '#0284c7', fg: '#0c4a6e' }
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
            isMoving: v.role === 'haul' || v.role === 'patrol' || v.role === 'academy' || v.role === 'drill',
            showTool,
            tendrilTarget,
            isHovered: isHov,
            lanternGlow: sw.lanternGlow,
            morale: viewData.morale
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
      const drawn = drawTrackedSprite(ctx, raidKey, bx, by, isOcean ? 26 : 24, isOcean ? 24 : 26, {
        isOcean, flipX: true, shadow: true
      });
      if (!drawn) {
        drawPixelOvalShadow(ctx, bx, by + 12, 11, 3);
        drawOutlinedRect(ctx, bx - 8, by - 8, 16, 16, '#be123c', '#0f172a');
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
      ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
      ctx.lineWidth = 1.5;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.arc(Math.round(x), Math.round(y), Math.round(r * 0.82), 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    if (showBadge || isHov) {
      drawPixelPill(ctx, x, y + Math.round(r * 0.72) + 8, label, {
        bg: isHov ? '#fef3c7' : '#f8fafc',
        border: isHov ? '#b45309' : (isOcean ? '#0284c7' : '#334155'),
        fg: isHov ? '#78350f' : (isOcean ? '#0c4a6e' : '#0f172a')
      });
    }
  }

  function renderSubScene(ctx, zoneId, dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const sw = computeSeasonWeights(viewData);
    const lanternGlow = sw.lanternGlow;
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const raid = viewData && viewData.raid;
    const hasRaidHere = !!(raid && raid.phase !== 'none' && raid.zone === zoneId);
    const unified = !!(viewData && viewData.unified) || !!(state && state.unified);

    updateSubVillagers(zoneId, dt, t, state, viewData);
    const villagers = subVillagers[zoneId] || [];

    if (zoneId === 'capital') {
      const L = getSubLayout('capital', isOcean);
      const progFlags = computeZoneProgression('capital', state).flags;
      const hasWonder = !!techs.lighthouse_blueprint || ws >= 1;
      const hasMint = (b.imperial_mint || 0) > 0;
      const hasBoiler = (b.steam_boiler || 0) > 0;
      const hasPrinting = (b.printing_hall || 0) > 0;
      const hasHospital = (b.field_hospital || 0) > 0;

      const hovWonder = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'inspect_wonder';
      const hovMint = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'collect_mint';
      const hovPress = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'press_books';

      // 中枢帝国喷泉 / 热泉核心
      drawCapitalCenterpiece(ctx, L.centerPos[0], L.centerPos[1], t, isOcean, lanternGlow, progFlags.plaza, unified);

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      // 1. 四阶铁器奇观（北部高台 [208, 60]）
      if (hasWonder) {
        pushE(L.wonderPos[1], () => drawIronWonder(ctx, L.wonderPos[0], L.wonderPos[1], ws, t, isOcean, lanternGlow, false, hovWonder));
      }
      // 2. 帝国铸币厂 / 深海铭币署（东北八角/圆台）
      if (hasMint) {
        pushE(L.mintPos[1], () => drawIronMintSprite(ctx, L.mintPos[0], L.mintPos[1], t, isOcean, lanternGlow, sceneSim.mintFlash, 0.94, hovMint));
      }
      // 3. 实验蒸汽锅炉 / 热泉压气动力机（西台）
      if (hasBoiler) {
        pushE(L.boilerPos[1], () => drawIronBoilerSprite(ctx, L.boilerPos[0], L.boilerPos[1], t, isOcean, lanternGlow, true, 0.92, false));
      }
      // 4. 帝国印书坊 / 声纹铭印厅（东台）
      if (hasPrinting) {
        pushE(L.printingPos[1], () => drawIronPrintingSprite(ctx, L.printingPos[0], L.printingPos[1], t, isOcean, lanternGlow, (state && state.pressBoostTimer > 0), sceneSim.pressFlash, 0.90, hovPress, 'bld_i_ocean_academy'));
      }
      // 5. 战地医馆 / 深海疗愈舱（南台，含翡翠十字医疗信标）
      if (hasHospital) {
        pushE(L.hospitalPos[1], () => drawIronHospitalSprite(ctx, L.hospitalPos[0], L.hospitalPos[1], t, isOcean, lanternGlow, 0.96));
      }
      // 6. 多阶住房（帝国公寓/钢骨礁厦优先占前排内环 + 石砌连屋/玄武礁居补位）
      const hSlots = L.houseSlots;
      const insulaN = Math.min(hSlots.length, b.grand_insula || 0);
      const houseN = Math.min(hSlots.length - insulaN, b.stone_townhouse || 0);
      for (let i = 0; i < insulaN; i++) {
        const [hx, hy] = hSlots[i];
        pushE(hy, () => drawIronHouseSprite(ctx, hx, hy, true, isOcean, lanternGlow, 0.78));
      }
      for (let i = 0; i < houseN; i++) {
        const [hx, hy] = hSlots[insulaN + i];
        pushE(hy, () => drawIronHouseSprite(ctx, hx, hy, false, isOcean, lanternGlow, 0.84));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'capital', villagers, t, viewData, (v) => {
        if (v.role === 'mint') return L.mintPos;
        if (v.role === 'printing') return L.printingPos;
        if (v.role === 'boiler') return L.boilerPos;
        return L.centerPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'capital');
      drawSubSceneRaiders(ctx, 'capital', t, viewData, L.raidPos[0], L.raidPos[1]);

      // 顶层交互标牌
      if (hasWonder) {
        const wName = (profile && profile.wonderName) || (isOcean ? '裂谷钢骨观测穹顶' : '星仪大图书馆与钢铁灯塔');
        if (viewData.badgesVisible !== false || hovWonder) {
          drawPixelPill(ctx, L.wonderPos[0], L.wonderPos[1] + 9, `${wName} ${ws}/4`, {
            bg: hovWonder ? '#fef3c7' : (ws >= 4 ? '#fefce8' : '#f8fafc'),
            border: hovWonder ? '#b45309' : (ws >= 4 ? '#ca8a04' : (isOcean ? '#0284c7' : '#334155')),
            fg: hovWonder ? '#78350f' : (ws >= 4 ? '#854d0e' : '#0f172a')
          });
        }
      }
      if (hasMint) {
        drawHotspotCue(ctx, L.mintPos[0], L.mintPos[1] - 12, 22, isOcean ? '巡查铭币署' : '巡查铸币厂', hovMint, viewData.badgesVisible !== false, isOcean);
      } else {
        drawHotspotCue(ctx, L.centerPos[0], L.centerPos[1], 24, isOcean ? '巡视裂谷帝都' : '巡视帝国王都', hovMint, viewData.badgesVisible !== false, isOcean);
      }
      if (hasPrinting) {
        drawHotspotCue(ctx, L.printingPos[0], L.printingPos[1] - 12, 22, isOcean ? '督印声纹晶典' : '督印帝国典籍', hovPress, viewData.badgesVisible !== false, isOcean);
      }

    } else if (zoneId === 'steelworks') {
      const L = getSubLayout('steelworks', isOcean);
      const hasIronMine = (b.iron_mine || 0) > 0;
      const hasCoalMine = (b.coal_mine || 0) > 0;
      const hasCoalTech = !!techs.coal_prospecting || hasCoalMine;
      const hasFurnace = (b.blast_furnace || 0) > 0;
      const hasCement = (b.cement_mill || 0) > 0;
      const hasGlass = (b.glass_foundry || 0) > 0;
      const hasBoiler = (b.steam_boiler || 0) > 0;
      const fur = (viewData && viewData.furnace) || (state && state.furnace) || {};
      const steelActive = (fur.activeSteelSlots || fur.steelModeSlots || 0) > 0;
      const boosted = !!(state && state.furnaceBoostTimer > 0);

      const hovOre = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'mine_iron_coal';
      const hovBlast = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'stoke_blast';
      const hovCement = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'pour_cement';

      // 1. 崖壁赤铁矿脉 & 煤炭/硫碳矿脉闪光
      for (let i = 0; i < L.ironVein.glints.length; i++) {
        const [gx, gy] = L.ironVein.glints[i];
        if (Math.sin(t * 4.4 + i * 1.7) > 0.15) {
          px(ctx, gx, gy - 2, '#fb923c', 1, 5);
          px(ctx, gx - 2, gy, '#fb923c', 5, 1);
          px(ctx, gx, gy, '#fef08a', 1, 1);
        }
      }
      drawBayerPixelLight(ctx, L.ironVein.x, L.ironVein.y, 24, 'rgba(234, 88, 12, 0.42)', 0.36);

      if (hasCoalTech) {
        for (let i = 0; i < L.coalVein.glints.length; i++) {
          const [gx, gy] = L.coalVein.glints[i];
          if (Math.sin(t * 5.0 + i * 1.5) > 0.15) {
            const c = isOcean ? '#38bdf8' : '#cbd5e1';
            px(ctx, gx, gy - 2, c, 1, 5);
            px(ctx, gx - 2, gy, c, 5, 1);
            px(ctx, gx, gy, '#ffffff', 1, 1);
          }
        }
        drawBayerPixelLight(ctx, L.coalVein.x, L.coalVein.y, 24, isOcean ? 'rgba(56, 189, 248, 0.44)' : 'rgba(148, 163, 184, 0.38)', 0.36);
      }
      if (sceneSim.oreFlash > 0) {
        drawBayerPixelLight(ctx, L.ironVein.x, L.ironVein.y, 26, 'rgba(251, 146, 60, 0.78)', 0.68);
        if (hasCoalTech) drawBayerPixelLight(ctx, L.coalVein.x, L.coalVein.y, 26, isOcean ? 'rgba(56, 189, 248, 0.78)' : 'rgba(226, 232, 240, 0.78)', 0.68);
      }

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      // 崖脚矿井
      if (hasIronMine) {
        pushE(L.ironMinePos[1], () => drawIronMineSprite(ctx, L.ironMinePos[0], L.ironMinePos[1], t, false, isOcean, lanternGlow, isOcean ? 0.72 : 0.86, hovOre));
      }
      if (hasCoalMine) {
        pushE(L.coalMinePos[1], () => drawIronMineSprite(ctx, L.coalMinePos[0], L.coalMinePos[1], t, true, isOcean, lanternGlow, isOcean ? 0.74 : 0.86, hovOre));
      }

      // 5 座工业基座（水泥磨坊、双轴高炉、玻璃工坊、蒸汽锅炉/精钢锭堆、齿轮组件）
      if (hasCement) {
        pushE(L.cementPos[1], () => drawIronCementSprite(ctx, L.cementPos[0], L.cementPos[1], t, isOcean, lanternGlow, sceneSim.cementFlash, 0.94, hovCement));
      }
      if (hasFurnace) {
        pushE(L.furnacePos[1], () => drawIronFurnaceSprite(ctx, L.furnacePos[0], L.furnacePos[1], t, isOcean, lanternGlow, steelActive, boosted, sceneSim.furnaceFlare, 0.96, hovBlast));
      }
      if (hasGlass) {
        pushE(L.glassPos[1], () => drawIronGlassSprite(ctx, L.glassPos[0], L.glassPos[1], t, isOcean, lanternGlow, 0.90, false));
      }
      if (hasBoiler) {
        pushE(L.boilerPos[1], () => drawIronBoilerSprite(ctx, L.boilerPos[0], L.boilerPos[1], t, isOcean, lanternGlow, true, 0.92, false));
        if (hasFurnace) {
          pushE(L.steelPropAltPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', L.steelPropAltPos[0], L.steelPropAltPos[1], 0.88, { isOcean }));
        }
      } else if (hasFurnace) {
        pushE(L.steelPropPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', L.steelPropPos[0], L.steelPropPos[1], 0.96, { isOcean }));
      }
      if (hasFurnace || !!techs.mechanical_gears || hasBoiler) {
        pushE(L.gearsPropPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', L.gearsPropPos[0], L.gearsPropPos[1], 0.96, { isOcean }));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'steelworks', villagers, t, viewData, (v) => {
        if (v.role === 'iron_vein') return [L.ironVein.x, L.ironVein.y];
        if (v.role === 'coal_vein') return [L.coalVein.x, L.coalVein.y];
        if (v.role === 'cement') return L.cementPos;
        if (v.role === 'glass') return L.glassPos;
        return L.furnacePos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawSubSceneRaiders(ctx, 'steelworks', t, viewData, L.raidPos[0], L.raidPos[1]);

      drawHotspotCue(ctx, L.ironVein.x, L.ironVein.y + 4, 22, isOcean ? '采裂谷铁砂' : '深采赤铁矿脉', hovOre, viewData.badgesVisible !== false, isOcean);
      if (hasCoalTech) {
        drawHotspotCue(ctx, L.coalVein.x, L.coalVein.y + 4, 22, isOcean ? '采热泉硫碳' : '开采煤炭矿层', hovOre, viewData.badgesVisible !== false, isOcean);
      }
      drawHotspotCue(ctx, L.furnacePos[0], L.furnacePos[1] - 10, 15,
        hasFurnace ? (isOcean ? (steelActive ? '热泉精炼合金钢' : '增压热泉高炉') : (steelActive ? '鼓风旺炉炼精钢' : '鼓风旺炉')) : (isOcean ? '整备裂谷铸坪' : '整备初锻铁坪'),
        hovBlast, viewData.badgesVisible !== false, isOcean);
      drawHotspotCue(ctx, L.cementPos[0], L.cementPos[1] - 10, 14,
        hasCement ? (isOcean ? '压合火山灰水泥' : '搅炼灰浆水泥') : (isOcean ? '采整玄武岩粉' : '整备灰浆石料'),
        hovCement, viewData.badgesVisible !== false, isOcean);

    } else if (zoneId === 'academy') {
      const L = getSubLayout('academy', isOcean);
      const hasAcademy = (b.grand_academy || 0) > 0;
      const hasObs = (b.observatory || 0) > 0;
      const hasPrinting = (b.printing_hall || 0) > 0;
      const powered = isAcademyPowered(state, viewData);
      const obsBoosted = !!(state && state.observeBoostTimer > 0);
      const pressBoosted = !!(state && state.pressBoostTimer > 0);

      const hovAcad = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'debate_academy';
      const hovObs = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'observe_stars';
      const hovPress = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'press_books';

      // 中央铜仪罗盘 / 深海声学星仪微光
      if (powered || lanternGlow > 0.14 || isOcean) {
        drawBayerPixelLight(ctx, L.centerPos[0], L.centerPos[1], powered ? 32 : Math.round(18 + lanternGlow * 8),
          isOcean ? 'rgba(56, 189, 248, 0.46)' : (powered ? 'rgba(125, 211, 252, 0.42)' : 'rgba(251, 191, 36, 0.38)'),
          powered ? 0.48 : 0.28 + lanternGlow * 0.16);
      }

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      if (hasAcademy) {
        pushE(L.academyPos[1], () => drawIronAcademySprite(ctx, L.academyPos[0], L.academyPos[1], t, isOcean, lanternGlow, powered, sceneSim.academyFlash, 0.96, hovAcad));
      }
      if (hasObs) {
        pushE(L.observatoryPos[1], () => drawIronObservatorySprite(ctx, L.observatoryPos[0], L.observatoryPos[1], t, isOcean, lanternGlow, powered, obsBoosted, sceneSim.obsFlash, 0.96, hovObs));
      }
      if (hasPrinting) {
        pushE(L.printingPos[1], () => drawIronPrintingSprite(ctx, L.printingPos[0], L.printingPos[1], t, isOcean, lanternGlow, pressBoosted, sceneSim.pressFlash, 0.94, hovPress, 'bld_i_ocean_house'));
      }
      // 机械星仪齿轮模型（建起学院/观星台或研究大型星仪即显现）
      if (hasAcademy || hasObs || !!techs.grand_astrolabe || !!techs.mechanical_clock) {
        pushE(L.gearsPos[1], () => {
          const box = drawBuildingSprite(ctx, 'bld_i_prop_gears', L.gearsPos[0], L.gearsPos[1], 1.0, { isOcean });
          if (box && (powered || lanternGlow > 0.16)) {
            drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.45), 14,
              isOcean ? 'rgba(103, 232, 249, 0.50)' : 'rgba(253, 224, 71, 0.46)', 0.28 + (powered ? 0.18 : lanternGlow * 0.16));
          }
        });
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'academy', villagers, t, viewData, (v) => {
        if (v.role === 'observatory') return L.observatoryPos;
        if (v.role === 'printing') return L.printingPos;
        if (v.role === 'gears') return L.gearsPos;
        return L.academyPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'academy');

      drawHotspotCue(ctx, L.academyPos[0], L.academyPos[1] - 12, 20,
        isOcean ? '博物总院论辩' : '帝国学院论辩', hovAcad, viewData.badgesVisible !== false, isOcean);
      if (hasObs || !!techs.optical_lenses) {
        drawHotspotCue(ctx, L.observatoryPos[0], L.observatoryPos[1] - 14, 19,
          isOcean ? (powered ? '🔭 晶镜观潮(通电)' : '晶镜观潮校准') : (powered ? '🔭 观星台(通电)' : '光学观星校准'),
          hovObs, viewData.badgesVisible !== false, isOcean);
      }
      if (hasPrinting) {
        drawHotspotCue(ctx, L.printingPos[0], L.printingPos[1] - 12, 20,
          isOcean ? '铭印学术晶板' : '印书坊督印期刊', hovPress, viewData.badgesVisible !== false, isOcean);
      }

    } else if (zoneId === 'estate') {
      const L = getSubLayout('estate', isOcean);
      const activePlots = getEstateActivePlots(state);
      const hasSilo = (b.iron_silo || 0) > 0;
      const mills = b.watermill_estate || 0;
      const hasMill = mills > 0;
      const powerSlots = (state && state.power && state.power.millPowerSlots) || 0;

      drawEstateFlumeEffects(ctx, L, t, hasMill || activePlots > 0, powerSlots > 0 || (state && state.millBoostTimer > 0), isOcean);

      for (let i = 0; i < L.cropPlots.length; i++) {
        if (i >= activePlots) continue;
        const plot = L.cropPlots[i];
        const ps = sceneSim.farmPlots[i];
        const isHov = hoveredTarget && hoveredTarget.kind === 'plot' && hoveredTarget.plotIdx === i;
        drawEstateCropPlot(ctx, plot, ps, true, t, viewData);
        if (isHov) {
          ctx.save();
          ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
          ctx.lineWidth = 1.5;
          ctx.setLineDash([3, 2]);
          ctx.strokeRect(plot.x + 1, plot.y + 1, plot.w - 2, plot.h - 2);
          ctx.restore();
        }
      }

      const drawables = [];
      const seqRef = { n: 0 };
      const hovSilo = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'check_silo';
      const hovMill = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'toggle_mill_wheel';

      if (hasSilo) {
        drawables.push({
          y: L.siloPad.footY,
          order: seqRef.n++,
          draw: () => drawIronSiloSprite(ctx, L.siloPad.x, L.siloPad.footY, isOcean, lanternGlow, sceneSim.siloFlash, 0.96, hovSilo)
        });
      }
      if (hasMill) {
        drawables.push({
          y: L.millPad.footY,
          order: seqRef.n++,
          draw: () => drawIronWatermillSprite(ctx, L.millPad.x, L.millPad.footY, t, isOcean, lanternGlow, powerSlots, mills, sceneSim.millFlash, 0.94, hovMill)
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
            const drawn = drawTrackedSprite(ctx, pestKey, pxX, pyY + Math.sin(t * 8) * 1.5, isOcean ? 18 : 20, isOcean ? 18 : 16, {
              isOcean, flipX: Math.sin(t * 2) < 0, shadow: true
            });
            if (!drawn) {
              drawPixelOvalShadow(ctx, pxX, pyY + 9, 10, 3);
              drawPixelOval(ctx, pxX, pyY, 6, 5, isOcean ? '#581c87' : '#65a30d', isOcean ? '#c084fc' : '#bef264', isOcean ? '#3b0764' : '#365314', '#142614');
            }
          }
        });
      }

      if (activePlots > 0) {
        pushSubVillagersToQueue(drawables, seqRef, ctx, 'estate', villagers, t, viewData, (v, idx) => {
          const p = L.cropPlots[idx % activePlots];
          return [p.cx, p.cy];
        });
      }

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'estate');

      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) {
        const plot = L.cropPlots[sceneSim.farmPest.plotIdx % L.cropPlots.length];
        drawPixelPill(ctx, plot.cx, plot.cy - 14, isOcean ? '🟣 清除噬藻海胆' : '🐛 点击除害护庄', { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' });
      }
      if (hasSilo) {
        drawHotspotCue(ctx, L.siloPad.x, L.siloPad.y, 24, isOcean ? '巡检钢骨保鲜仓' : '巡检铁箍粮仓', hovSilo, viewData.badgesVisible !== false, isOcean);
      }
      const millLabel = hasMill
        ? (isOcean ? `⚡潮汐轮机 ${powerSlots}/${mills}` : `⚡水车动力 ${powerSlots}/${mills}`)
        : (isOcean ? '调试潮汐流道' : '调试水车流道');
      drawHotspotCue(ctx, L.millPad.x, L.millPad.y, 24, millLabel, hovMill, viewData.badgesVisible !== false, isOcean);

      if (viewData.badgesVisible !== false && activePlots > 0) {
        const pestIdx = (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) ? sceneSim.farmPest.plotIdx : -1;
        const ripeIdx = sceneSim.farmPlots.findIndex((p, idx) => idx < activePlots && p.growth >= 0.85 && idx !== pestIdx);
        if (ripeIdx >= 0) {
          const rp = L.cropPlots[ripeIdx];
          drawPixelPill(ctx, rp.cx, rp.y - 4 + Math.round(Math.sin(t * 4) * 1.5), isOcean ? '✨ 藻园可收' : '✨ 庄园可收', {
            bg: '#fefce8', border: '#ca8a04', fg: '#854d0e'
          });
        }
      }

    } else if (zoneId === 'citadel') {
      const L = getSubLayout('citadel', isOcean);
      const hasFortress = (b.iron_fortress || 0) > 0;
      const hasPort = (b.grand_port || 0) > 0;
      const hasHospital = (b.field_hospital || 0) > 0;
      const shipCount = ((viewData && viewData.tradeCount > 0) || (b.grand_port || 0) >= 2) ? 2 : 1;

      // 海湾/深海航道水波微光
      for (let i = 0; i < 8; i++) {
        const wx = 18 + ((i * 31 + Math.floor(t * 14)) % 228);
        const wy = 166 + (i % 4) * 15;
        px(ctx, wx, wy, isOcean ? 'rgba(125, 211, 252, 0.52)' : 'rgba(240, 249, 255, 0.72)', 7, 1);
      }

      const hovDrill = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'drill_legion';
      const hovPort = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'dispatch_port';
      const hovProv = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'inspect_province';

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      if (hasFortress) {
        pushE(L.fortressPos[1], () => drawIronFortressSprite(ctx, L.fortressPos[0], L.fortressPos[1], t, isOcean, lanternGlow, (state && state.drillBoostTimer > 0), hasRaidHere, sceneSim.drillFlash, 0.98, hovDrill));
      }
      if (hasHospital) {
        pushE(L.hospitalPos[1], () => drawIronHospitalSprite(ctx, L.hospitalPos[0], L.hospitalPos[1], t, isOcean, lanternGlow, 0.86));
      }
      if (hasPort) {
        pushE(L.portPos[1], () => drawIronPortSprite(ctx, L.portPos[0], L.portPos[1], t, isOcean, lanternGlow, sceneSim.portFlash, 0.96, hovPort));
      }
      // 行省拱门/信标台（三省旗帜 + 大一统金辉）
      pushE(L.provincePos[1], () => drawProvinceMilestone(ctx, L.provincePos[0], L.provincePos[1], t, isOcean, lanternGlow, state, viewData, hovProv));

      // 沿要塞驰道穿梭的帝国商车 / 深海货队
      const subCv = sceneSim.convoys[2];
      const cvPath = [[226, 126], [294, 156], [358, 184]];
      const cvPos = samplePolyline(cvPath, subCv.u);
      pushE(cvPos.y + 4, () => drawConvoySprite(ctx, cvPos.x, cvPos.y, t, isOcean, lanternGlow, (cvPos.dx * subCv.dir) < 0, 0.82));

      // 帝国铁首卡拉克巨舰（spr_iron_carrack） / 重钢潜水货艇（spr_iron_sub_freighter）
      for (let i = 0; i < shipCount; i++) {
        const sh = sceneSim.ships[i];
        const isThisHov = hovPort && hoveredTarget.shipIdx === i;
        pushE(sh.y + 8, () => drawImperialShip(ctx, sh.x, sh.y, t, isOcean, lanternGlow, sh.flipX, 0.96, isThisHov));
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'citadel', villagers, t, viewData, (v) => {
        if (v.role === 'port') return L.portPos;
        if (v.role === 'province') return L.provincePos;
        return L.fortressPos;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawAmbientWildlife(ctx, t, isOcean, sw, 'citadel');
      drawSubSceneRaiders(ctx, 'citadel', t, viewData, L.raidPos[0], L.raidPos[1]);

      drawHotspotCue(ctx, L.fortressPos[0], L.fortressPos[1] - 12, 24,
        hasFortress ? (isOcean ? '钢甲卫团演武' : '铁甲军团演武') : (isOcean ? '检阅裂谷海防' : '检阅边关要隘'),
        hovDrill, viewData.badgesVisible !== false, isOcean);
      drawHotspotCue(ctx, L.portPos[0], L.portPos[1] - 12, 24,
        hasPort ? (isOcean ? '催发洋流总港' : '催发帝国大港') : (isOcean ? '整备深海泊位' : '整备深水港湾'),
        hovPort, viewData.badgesVisible !== false, isOcean);
      const provN = getIntegratedProvinceCount(state, viewData);
      drawHotspotCue(ctx, L.provincePos[0], L.provincePos[1] - 8, 22,
        unified ? (isOcean ? '👑 诸海一统' : '👑 帝国一统') : (isOcean ? `经略三海省 (${provN}/3)` : `经略三行省 (${provN}/3)`),
        hovProv, viewData.badgesVisible !== false, isOcean);
    }
  }

  // =========================================================================
  // 10. 平滑连续四季光效、流动云影/水下焦散、冬日暖灯与 4/4 灯塔光束、四季粒子
  // =========================================================================
  function drawCloudShadows(ctx, t, intensity) {
    if (intensity <= 0.04) return;
    const clouds = [
      { x0: 40, y0: 44, rx: 46, ry: 18, spd: 8.5 },
      { x0: 210, y0: 118, rx: 58, ry: 22, spd: 6.8 },
      { x0: 340, y0: 176, rx: 48, ry: 18, spd: 7.6 }
    ];
    ctx.fillStyle = `rgba(15, 23, 42, ${(0.11 * intensity).toFixed(3)})`;
    for (let i = 0; i < clouds.length; i++) {
      const c = clouds[i];
      const cx = ((c.x0 + t * c.spd) % (WORLD_W + c.rx * 2)) - c.rx;
      const cy = c.y0 + Math.sin(t * 0.25 + i * 2.1) * 5;
      const minY = Math.max(0, Math.floor(cy - c.ry));
      const maxY = Math.min(WORLD_H - 1, Math.ceil(cy + c.ry));
      for (let y = minY; y <= maxY; y += 2) {
        const ny = (y - cy) / c.ry;
        const span = Math.round(c.rx * Math.sqrt(Math.max(0, 1 - ny * ny)));
        const xs = Math.max(0, Math.round(cx - span));
        const xe = Math.min(WORLD_W - 1, Math.round(cx + span));
        const bRow = BAYER4[y & 3];
        for (let x = xs; x <= xe; x += 2) {
          const nx = (x - cx) / c.rx;
          const d = nx * nx + ny * ny;
          if (d < 0.55 || bRow[x & 3] < 0.45) {
            ctx.fillRect(x, y, 2, 2);
          }
        }
      }
    }
  }

  function renderAtmosphere(ctx, dt, t, viewData, zoneId) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const weather = (viewData && viewData.weather) || (DATA && DATA.WEATHERS.sunny) || { id: 'sunny' };
    const sw = computeSeasonWeights(viewData);
    const isStorm = (weather.id === 'rain' || weather.id === 'storm');
    const isSnowW = (weather.id === 'snow');

    // 1. 连续平滑四季光照与生态微效（全年保持明朗清澈昼光，永不突兀切黑！）
    if (isOcean) {
      const beamInt = (0.14 + 0.14 * sw.summer + 0.06 * sw.spring) * (isStorm ? 0.55 : 1.0);
      drawBayerSunbeams(ctx, t, beamInt, 'rgba(186, 230, 253, 0.34)');
      // 水下光影焦散波纹
      for (let k = 0; k < 22; k++) {
        const cx = ((k * 43 + Math.sin(t * 0.9 + k * 1.7) * 14) % (WORLD_W - 12) + WORLD_W) % (WORLD_W - 12) + 6;
        const cy = ((k * 29 + Math.cos(t * 0.7 + k * 2.3) * 8) % (WORLD_H - 18) + WORLD_H) % (WORLD_H - 18) + 10;
        const shimmer = Math.sin(t * 2.4 + k * 1.9);
        if (shimmer > 0.22) {
          px(ctx, cx, cy, shimmer > 0.70 ? 'rgba(186, 230, 253, 0.56)' : 'rgba(125, 211, 252, 0.36)', shimmer > 0.70 ? 3 : 2, 1);
        }
      }
      if (sw.autumn > 0.05) {
        ctx.fillStyle = `rgba(217, 119, 6, ${(0.05 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.05 || isSnowW) {
        const wStrength = Math.max(sw.winter, isSnowW ? 0.7 : 0);
        ctx.fillStyle = `rgba(14, 116, 144, ${(0.11 * wStrength).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
    } else {
      if (sw.spring > 0.05) {
        ctx.fillStyle = `rgba(253, 242, 248, ${(0.04 * sw.spring).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.summer > 0.05) {
        drawBayerSunbeams(ctx, t, 0.24 * sw.summer * (isStorm ? 0.35 : 1.0), 'rgba(254, 243, 199, 0.36)');
      }
      if (sw.autumn > 0.05) {
        ctx.fillStyle = `rgba(245, 158, 11, ${(0.09 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.05 || isSnowW) {
        // 冬日清冷银白日光，澄澈通透、衬托暖窗与灯塔光柱！
        const wStrength = Math.max(sw.winter, isSnowW ? 0.65 : 0);
        ctx.fillStyle = `rgba(186, 214, 244, ${(0.14 * wStrength).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      // 柔和缓慢飘移的云影（春夏秋及微阴天呈现地面流动感）
      const cloudInt = clamp01(sw.spring * 0.65 + sw.summer * 0.90 + sw.autumn * 0.72 + (isStorm ? 0.35 : 0));
      drawCloudShadows(ctx, t, cloudInt);
    }

    // 2. 深秋至隆冬 4×4 Bayer 暖窗辉光 + 4/4 灯塔/声呐穹顶探照光束层（清冷冬昼中愈发明亮璀璨！）
    if (sw.lanternGlow > 0.14) {
      const g = sw.lanternGlow;
      const b = (lastState && lastState.buildings) || {};
      const ws = Math.max((lastState && lastState.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
      const warmCol = isOcean ? 'rgba(56, 189, 248, 0.44)' : 'rgba(251, 191, 36, 0.46)';
      const goldCol = isOcean ? 'rgba(186, 230, 253, 0.46)' : 'rgba(254, 240, 138, 0.52)';
      if (zoneId === 'overview') {
        drawBayerPixelLight(ctx, 208, 116, Math.round(34 + g * 16), warmCol, 0.22 + g * 0.24);
        if (ws >= 4) {
          const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
          const bCol = isOcean ? 'rgba(103, 232, 249, 0.64)' : 'rgba(254, 243, 199, 0.68)';
          drawBayerRotatingBeam(ctx, 208, 54, sweepAng, 74, 0.16, bCol, 0.36 + g * 0.34);
          drawBayerRotatingBeam(ctx, 208, 54, Math.PI - sweepAng, 74, 0.16, bCol, 0.36 + g * 0.34);
          drawBayerPixelLight(ctx, 208, 54, 14, goldCol, 0.34 + g * 0.28);
        } else if (ws >= 3) {
          drawBayerPixelLight(ctx, 208, 72, 24, goldCol, 0.24 + g * 0.24);
        }
        if ((b.blast_furnace || 0) > 0) {
          drawBayerPixelLight(ctx, 102, 56, 28, isOcean ? 'rgba(56,189,248,0.48)' : 'rgba(249,115,22,0.50)', 0.26 + g * 0.26);
        }
      } else if (zoneId === 'capital') {
        const L = getSubLayout('capital', isOcean);
        drawBayerPixelLight(ctx, L.centerPos[0], L.centerPos[1] - 4, 44, warmCol, 0.20 + g * 0.22);
        if (ws >= 4) {
          const cx = L.wonderPos[0] + (isOcean ? 1 : 0);
          const cy = L.wonderPos[1] - 49;
          const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
          const bCol = isOcean ? 'rgba(103, 232, 249, 0.70)' : 'rgba(254, 243, 199, 0.74)';
          drawBayerRotatingBeam(ctx, cx, cy, sweepAng, 170, 0.16, bCol, 0.42 + g * 0.36);
          drawBayerRotatingBeam(ctx, cx, cy, Math.PI - sweepAng, 170, 0.16, bCol, 0.42 + g * 0.36);
          drawBayerPixelLight(ctx, cx, cy, 20, goldCol, 0.38 + g * 0.30);
          px(ctx, cx - 1, cy - 1, '#ffffff', 3, 3);
        } else if (ws >= 1) {
          drawBayerPixelLight(ctx, L.wonderPos[0], L.wonderPos[1] - 28, 24, goldCol, 0.22 + g * 0.22);
        }
        if ((b.imperial_mint || 0) > 0) drawBayerPixelLight(ctx, L.mintPos[0], L.mintPos[1] - 14, 22, goldCol, 0.20 + g * 0.22);
        if ((b.steam_boiler || 0) > 0) drawBayerPixelLight(ctx, L.boilerPos[0], L.boilerPos[1] - 14, 22, isOcean ? 'rgba(56,189,248,0.46)' : 'rgba(251,146,60,0.46)', 0.22 + g * 0.22);
        if ((b.printing_hall || 0) > 0) drawBayerPixelLight(ctx, L.printingPos[0], L.printingPos[1] - 14, 22, warmCol, 0.20 + g * 0.20);
        if ((b.field_hospital || 0) > 0) drawBayerPixelLight(ctx, L.hospitalPos[0], L.hospitalPos[1] - 16, 22, 'rgba(52, 211, 153, 0.42)', 0.20 + g * 0.20);
      } else if (zoneId === 'steelworks') {
        const L = getSubLayout('steelworks', isOcean);
        const fCol = isOcean ? 'rgba(56, 189, 248, 0.52)' : 'rgba(249, 115, 22, 0.54)';
        if ((b.blast_furnace || 0) > 0) drawBayerPixelLight(ctx, L.furnacePos[0], L.furnacePos[1] - 16, 40, fCol, 0.30 + g * 0.28);
        if ((b.cement_mill || 0) > 0) drawBayerPixelLight(ctx, L.cementPos[0], L.cementPos[1] - 14, 26, warmCol, 0.22 + g * 0.22);
        if ((b.glass_foundry || 0) > 0) drawBayerPixelLight(ctx, L.glassPos[0], L.glassPos[1] - 14, 26, 'rgba(56, 189, 248, 0.48)', 0.24 + g * 0.24);
      } else if (zoneId === 'academy') {
        const L = getSubLayout('academy', isOcean);
        if ((b.grand_academy || 0) > 0) drawBayerPixelLight(ctx, L.academyPos[0], L.academyPos[1] - 16, 30, warmCol, 0.22 + g * 0.24);
        if ((b.observatory || 0) > 0) drawBayerPixelLight(ctx, L.observatoryPos[0], L.observatoryPos[1] - 28, 34, 'rgba(125, 211, 252, 0.52)', 0.26 + g * 0.26);
        if ((b.printing_hall || 0) > 0) drawBayerPixelLight(ctx, L.printingPos[0], L.printingPos[1] - 14, 24, warmCol, 0.22 + g * 0.20);
      } else if (zoneId === 'citadel') {
        const L = getSubLayout('citadel', isOcean);
        if ((b.iron_fortress || 0) > 0) drawBayerPixelLight(ctx, L.fortressPos[0], L.fortressPos[1] - 18, 30, warmCol, 0.24 + g * 0.24);
        if ((b.grand_port || 0) > 0) drawBayerPixelLight(ctx, L.portPos[0], L.portPos[1] - 14, 28, warmCol, 0.24 + g * 0.22);
        drawBayerPixelLight(ctx, L.provincePos[0], L.provincePos[1] - 10, 24, goldCol, 0.22 + g * 0.22);
      }
    }

    // 3. 四季与气象生态粒子（春花瓣/浮游光点 · 夏金芒/气泡 · 秋落叶/琥珀藻孢 · 冬飘雪/寒流海雪）
    for (let idx = 0; idx < weatherParticles.length; idx++) {
      const p = weatherParticles[idx];
      if (isOcean) {
        if (isStorm && idx % 2 === 0) {
          p.x -= (weather.id === 'storm' ? 92 : 64) * dt;
          p.y += Math.sin(t * 3 + p.phase) * 5 * dt;
          if (p.x < -8) { p.x = WORLD_W + 6; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, 'rgba(165, 243, 252, 0.58)', weather.id === 'storm' ? 6 : 4, 1);
        } else if ((sw.winter > 0.30 || isSnowW) && idx % 2 === 0) {
          // 寒流海雪粒子
          p.x -= 15 * dt;
          p.y += (8 + Math.sin(t * 1.4 + p.phase) * 4) * dt;
          if (p.x < -4) { p.x = WORLD_W + 4; p.y = Math.random() * WORLD_H; }
          if (p.y > WORLD_H + 4) { p.y = -2; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(224, 242, 254, 0.78)' : 'rgba(165, 243, 252, 0.68)', p.size, p.size);
        } else if (sw.autumn > 0.32 && idx % 3 === 0) {
          // 秋季琥珀藻孢随流翻涌
          p.x -= 14 * dt;
          p.y += Math.sin(t * 2.2 + p.phase) * 8 * dt;
          if (p.x < -4) { p.x = WORLD_W + 4; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, (idx % 2 === 0) ? 'rgba(251, 191, 36, 0.64)' : 'rgba(94, 234, 212, 0.60)', 2, 1);
        } else if (sw.spring > 0.32 && idx % 3 === 0) {
          // 春季暖流发光浮游微光
          p.y -= (5 + p.size * 3) * dt;
          p.x += Math.sin(t * 1.8 + p.phase) * 6 * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, (idx % 2 === 0) ? 'rgba(110, 231, 183, 0.68)' : 'rgba(103, 232, 249, 0.66)', 2, 1);
        } else {
          // 常态上升深海微泡
          p.y -= ((isStorm ? 14 : 8) + p.size * 5) * dt;
          p.x += (isStorm ? -18 : Math.sin(t * 2 + p.phase) * 4) * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          if (p.x < 0) p.x = WORLD_W;
          if (p.size >= 2) {
            px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.62)', 2, 2);
            px(ctx, p.x, p.y, 'rgba(255, 255, 255, 0.85)', 1, 1);
          } else {
            px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.58)', 1, 1);
          }
        }
      } else if (isStorm) {
        p.y += (weather.id === 'storm' ? 132 : 92) * dt;
        p.x -= 24 * dt;
        if (p.y > WORLD_H) { p.y = -5; p.x = Math.random() * (WORLD_W + 45); }
        px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.72)', 1, 5);
      } else if (sw.winter > 0.28 || isSnowW) {
        // 隆冬轻盈飘雪
        p.y += (16 + p.size * 4) * dt;
        p.x += Math.sin(t * 1.4 + p.phase) * 9 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(248, 250, 252, 0.88)', p.size, p.size);
      } else if (sw.autumn > 0.28 && idx % 2 === 0) {
        // 金秋飘落红叶与金叶
        p.y += (14 + p.size * 3) * dt;
        p.x += (Math.sin(t * 2.2 + p.phase) * 14 - 8) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * (WORLD_W + 30); }
        if (p.x < -4) p.x = WORLD_W + 4;
        px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(234, 88, 12, 0.82)' : 'rgba(245, 158, 11, 0.82)', 2, 1);
      } else if (sw.spring > 0.28 && idx % 2 === 0) {
        // 春季轻舞花瓣
        p.y += (9 + p.size * 2) * dt;
        p.x += (Math.sin(t * 1.9 + p.phase) * 11 + 5) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -4;
        px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(251, 207, 232, 0.84)' : 'rgba(255, 241, 242, 0.82)', 2, 1);
      } else if (weather.id === 'sunny') {
        // 盛夏微浮金尘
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
      ctx.fillStyle = '#0f172a';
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
      targetCtx.fillStyle = profile.isAquatic ? '#0c3547' : '#64748b';
      targetCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    const spriteSet = isActiveRender ? new Set() : null;
    activeSpriteTracker = spriteSet;
    try {
      if (effectiveZone === 'overview') {
        renderOverview(targetCtx, dt, t, state, viewData);
      } else {
        renderSubScene(targetCtx, effectiveZone, dt, t, state, viewData);
      }
    } finally {
      activeSpriteTracker = null;
      if (isActiveRender && spriteSet) {
        lastRenderedBuildingSprites = Array.from(spriteSet).sort();
      }
    }

    updateAndRenderFxParticles(targetCtx, dt, effectiveZone);
    renderAtmosphere(targetCtx, dt, t, viewData, effectiveZone);
  }

  // =========================================================================
  // 12. 命中检测（覆盖全部 17 项 onZoneAction + 5 大区域 + 23 物种小人）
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
        const rz = Z[raid.zone] || Z.citadel;
        if (Math.hypot(wx - rz.x, wy - (rz.y - 18)) <= 26) {
          return {
            kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
            desc: isOcean ? '直接督战钢甲卫团击退深海袭扰！' : '直接督战铁甲军团击退来犯敌寇！',
            x: rz.x, y: rz.y - 18
          };
        }
      }
      for (const zid of ['capital', 'steelworks', 'estate', 'academy', 'citadel']) {
        const z = Z[zid];
        const zDef = DATA && DATA.ZONE_BY_ID && DATA.ZONE_BY_ID[zid];
        if (Math.hypot(wx - z.x, wy - z.y) <= (z.r || 40)) {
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
      const rp = L.raidPos || [240, 146];
      if (Math.hypot(wx - rp[0], wy - rp[1]) <= 34) {
        return {
          kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
          desc: isOcean ? '点击督战痛击深海来敌，守卫海国！' : '点击督战痛击来犯之敌，守卫帝国！',
          x: rp[0], y: rp[1]
        };
      }
    }

    // 2. 庄园害虫 / 噬藻海胆
    if (activeZone === 'estate' && sceneSim.farmPest.active) {
      const activePlots = getEstateActivePlots(lastState);
      if (sceneSim.farmPest.plotIdx < activePlots) {
        const plot = getSubLayout('estate', isOcean).cropPlots[sceneSim.farmPest.plotIdx % 6];
        if (Math.hypot(wx - plot.cx, wy - plot.cy) <= 22) {
          return {
            kind: 'pest', id: 'clear_pest',
            label: isOcean ? '清除噬藻海胆' : '清除庄园害虫',
            desc: isOcean ? '点击立即清理啃食巨藻的海胆，保护藻园并获额外粮产！' : '点击立即除害护庄，保护收成并获额外粮产！',
            x: plot.cx, y: plot.cy
          };
        }
      }
    }

    // 3. 子场景族人小人互动
    const vList = subVillagers[activeZone] || [];
    for (let i = vList.length - 1; i >= 0; i--) {
      const v = vList[i];
      if (Math.hypot(wx - v.x, wy - v.y) <= 15) {
        const jName = getJobDisplayName(v.job, profile);
        const spName = (lastView.species && lastView.species.name) || '帝国公民';
        return {
          kind: 'villager',
          villagerId: v.id,
          villagerRef: v,
          id: 'inspire_villager',
          job: v.job,
          label: `${jName} · ${v.taskText}`,
          desc: `${spName}正在岗位忙碌中。点击鼓舞干劲，立刻收获对应产出！`,
          x: v.x, y: v.y
        };
      }
    }

    // 4. 五大子场景核心建筑与热点
    if (activeZone === 'capital') {
      const L = getSubLayout('capital', isOcean);
      const ws = Math.max(0, Math.min(4, Number((lastView && lastView.wonderStage != null) ? lastView.wonderStage : (lastState.wonderStage || 0))));
      const hasWonder = !!techs.lighthouse_blueprint || ws >= 1;
      const hasMint = (b.imperial_mint || 0) > 0;
      const hasPrinting = (b.printing_hall || 0) > 0;

      if (Math.hypot(wx - L.wonderPos[0], wy - (L.wonderPos[1] - 18)) <= 34 && (hasWonder || wy <= 64)) {
        const wName = profile.wonderName || (isOcean ? '裂谷钢骨观测穹顶' : '星仪大图书馆与钢铁灯塔');
        return {
          kind: 'action', id: 'inspect_wonder',
          tag: '时代奇观',
          meta: ws >= 4 ? '奇观已竣工 · 点击瞻仰并查看面板' : '点击跳转奇观工程面板推进建造',
          label: hasWonder ? `${wName}（${ws}/4 阶）` : `${wName} 圣基`,
          desc: ws >= 4
            ? (isOcean ? '璀璨的裂谷钢骨观测穹顶傲然落成，声呐光核照耀深海动力黎明！' : '巍峨的星仪大图书馆与钢铁灯塔矗立苍穹，旋转光柱照亮蒸汽黎明！')
            : (isOcean ? '深海铁器奇观正在北侧高台稳步推进。点击查看建造进度。' : '铁器时代奇观正在北侧高台稳步推进。点击查看建造进度。'),
          x: L.wonderPos[0], y: L.wonderPos[1] - 18
        };
      }
      if (hasMint && Math.hypot(wx - L.mintPos[0], wy - (L.mintPos[1] - 16)) <= 28) {
        return {
          kind: 'action', id: 'collect_mint',
          tag: isOcean ? '深海铭币署' : '帝国铸币厂',
          label: isOcean ? '巡查深海铭币署' : '巡查帝国铸币厂',
          desc: isOcean ? '核验深海合金铭币铸造与税账，立即收获一笔铭币！' : '核验帝国标准铸币与税账，立即征收一笔帝国铸币！',
          x: L.mintPos[0], y: L.mintPos[1] - 14
        };
      }
      if (hasPrinting && Math.hypot(wx - L.printingPos[0], wy - (L.printingPos[1] - 16)) <= 28) {
        return {
          kind: 'action', id: 'press_books',
          tag: isOcean ? '声纹铭印厅' : '帝国印书坊',
          label: isOcean ? '督印声纹晶典' : '督印帝国典籍',
          desc: isOcean ? '加速复制声纹学术晶板：25 秒博物提速 +20% 并立刻收获深海博物学！' : '加速刊印科学期刊与工程图谱：25 秒科研提速 +20% 并立刻收获学院科学！',
          x: L.printingPos[0], y: L.printingPos[1] - 14
        };
      }
      if (Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 34) {
        return {
          kind: 'action', id: 'collect_mint',
          label: isOcean ? '巡视裂谷帝都' : '巡视帝国王都',
          desc: isOcean ? '巡查深海帝都中枢与铭币账目，立即收获一笔深海铭币！' : '巡查帝国王都中枢与税账，立即收获一笔帝国铸币！',
          x: L.centerPos[0], y: L.centerPos[1]
        };
      }
    } else if (activeZone === 'steelworks') {
      const L = getSubLayout('steelworks', isOcean);
      const hasIronMine = (b.iron_mine || 0) > 0;
      const hasCoalMine = (b.coal_mine || 0) > 0;
      const hasCoalTech = !!techs.coal_prospecting || hasCoalMine;
      const hasBoiler = (b.steam_boiler || 0) > 0;

      if (Math.hypot(wx - L.ironVein.x, wy - L.ironVein.y) <= L.ironVein.r ||
          (hasIronMine && Math.hypot(wx - L.ironMinePos[0], wy - (L.ironMinePos[1] - 14)) <= 26)) {
        return {
          kind: 'action', id: 'mine_iron_coal',
          label: isOcean ? '采裂谷铁砂脉' : '深采赤铁矿脉',
          desc: isOcean ? '沿裂谷岩壁采掘富铁矿砂与伴生热泉硫碳！' : '挥镐开采富含赤铁的矿脉与伴生煤炭！',
          x: L.ironVein.x, y: L.ironVein.y
        };
      }
      if ((hasCoalTech && Math.hypot(wx - L.coalVein.x, wy - L.coalVein.y) <= L.coalVein.r) ||
          (hasCoalMine && Math.hypot(wx - L.coalMinePos[0], wy - (L.coalMinePos[1] - 14)) <= 26)) {
        return {
          kind: 'action', id: 'mine_iron_coal',
          label: isOcean ? '采热泉硫碳带' : '开采煤炭矿层',
          desc: isOcean ? '沿黑烟囱沉积带采掘高能硫碳与铁砂！' : '深入乌黑煤层采掘高热煤炭与铁矿！',
          x: L.coalVein.x, y: L.coalVein.y
        };
      }
      if (Math.hypot(wx - L.furnacePos[0], wy - (L.furnacePos[1] - 16)) <= 32 ||
          (hasBoiler && Math.hypot(wx - L.boilerPos[0], wy - (L.boilerPos[1] - 16)) <= 28)) {
        return {
          kind: 'action', id: 'stoke_blast',
          label: isOcean ? '增压双轴热泉高炉' : '鼓风旺炉炼钢',
          desc: isOcean ? '25 秒内热泉高炉提速 +30%，原料充足时立刻压炼合金钢或熟铁！' : '25 秒内鼓风高炉提速 +30%，原料充足时立刻锻出精钢或熟铁！',
          x: L.furnacePos[0], y: L.furnacePos[1] - 14
        };
      }
      if (Math.hypot(wx - L.cementPos[0], wy - (L.cementPos[1] - 14)) <= 30) {
        return {
          kind: 'action', id: 'pour_cement',
          label: isOcean ? '压合火山灰水泥' : '搅炼灰浆水泥',
          desc: isOcean ? '原料充足时立刻压合 1 份火山灰水泥，否则补采一批玄武岩块！' : '原料充足时立刻搅炼 1 份灰浆水泥，否则补采一批石料！',
          x: L.cementPos[0], y: L.cementPos[1] - 14
        };
      }
      if ((b.glass_foundry || 0) > 0 && Math.hypot(wx - L.glassPos[0], wy - (L.glassPos[1] - 14)) <= 28) {
        return {
          kind: 'action', id: 'stoke_blast',
          label: isOcean ? '加温晶镜熔室' : '鼓风光学玻璃窑',
          desc: isOcean ? '增压升温熔室，提速工区 25 秒并助炼精钢/熟铁！' : '鼓风助燃熔窑，提速工区 25 秒并助炼精钢/熟铁！',
          x: L.glassPos[0], y: L.glassPos[1] - 14
        };
      }
    } else if (activeZone === 'academy') {
      const L = getSubLayout('academy', isOcean);
      const hasPrinting = (b.printing_hall || 0) > 0;

      if (Math.hypot(wx - L.observatoryPos[0], wy - (L.observatoryPos[1] - 18)) <= 30) {
        return {
          kind: 'action', id: 'observe_stars',
          tag: isOcean ? '晶镜观潮台' : '光学观星台',
          label: isOcean ? '晶镜观潮校准' : '光学观星校准',
          desc: isOcean ? '校准耐压晶镜与声呐阵列：25 秒博物学 +25% 并立即收获深海博物学！' : '校准折射望远镜观测星轨：25 秒科学 +25% 并立即收获学院科学！',
          x: L.observatoryPos[0], y: L.observatoryPos[1] - 16
        };
      }
      if (hasPrinting && Math.hypot(wx - L.printingPos[0], wy - (L.printingPos[1] - 14)) <= 28) {
        return {
          kind: 'action', id: 'press_books',
          tag: isOcean ? '声纹铭印厅' : '帝国印书坊',
          label: isOcean ? '督印声纹晶典' : '督印科学期刊',
          desc: isOcean ? '批量复制学术声纹晶板：25 秒提速 +20% 并立刻收获深海博物学！' : '批量刊印工程图谱与期刊：25 秒提速 +20% 并立刻收获学院科学！',
          x: L.printingPos[0], y: L.printingPos[1] - 14
        };
      }
      if (Math.hypot(wx - L.academyPos[0], wy - (L.academyPos[1] - 16)) <= 34 ||
          Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 30) {
        return {
          kind: 'action', id: 'debate_academy',
          tag: isOcean ? '深海博物总院' : '帝国学院',
          label: isOcean ? '博物总院论辩' : '帝国学院论辩',
          desc: isOcean ? '组织深海学者展开格物论辩，立即收获丰厚深海博物学！' : '组织学院学者展开格物论辩，立即收获丰厚学院科学！',
          x: L.academyPos[0], y: L.academyPos[1] - 14
        };
      }
    } else if (activeZone === 'estate') {
      const L = getSubLayout('estate', isOcean);
      const hasSilo = (b.iron_silo || 0) > 0;
      if (hasSilo && Math.hypot(wx - L.siloPad.x, wy - L.siloPad.y) <= L.siloPad.r) {
        return {
          kind: 'action', id: 'check_silo',
          label: isOcean ? '巡检钢骨保鲜仓' : '巡检铁箍粮仓',
          desc: isOcean ? '巡检冷流保鲜仓：40 秒内损耗减半并抢救余粮！' : '通风巡检铁箍粮仓：40 秒内腐败减半并抢救余粮！',
          x: L.siloPad.x, y: L.siloPad.y
        };
      }
      if (Math.hypot(wx - L.millPad.x, wy - L.millPad.y) <= L.millPad.r) {
        const mills = b.watermill_estate || 0;
        const pSlots = (lastState.power && lastState.power.millPowerSlots) || 0;
        return {
          kind: 'action', id: 'toggle_mill_wheel',
          tag: isOcean ? '潮汐轮机' : '水车动力',
          label: mills > 0
            ? (isOcean ? `切换潮汐轮机（现 ${pSlots}/${mills} 供能）` : `切换水车轮轴（现 ${pSlots}/${mills} 供能）`)
            : (isOcean ? '调试潮汐流道' : '调试水车流道'),
          desc: mills > 0
            ? (isOcean ? '点击循环切换轮机动力槽位（+2 MW/座）并令藻园提速 25 秒！' : '点击循环切换磨粮 ↔ 机械动力（+2 MW/座）并令庄园提速 25 秒！')
            : (isOcean ? '疏通潮汐引流并收获一批轮作藻贝！' : '调试溪流闸口并收获一批粮产！'),
          x: L.millPad.x, y: L.millPad.y
        };
      }
      const activePlots = getEstateActivePlots(lastState);
      for (let i = 0; i < activePlots && i < L.cropPlots.length; i++) {
        const p = L.cropPlots[i];
        if (wx >= p.x && wx <= p.x + p.w && wy >= p.y && wy <= p.y + p.h) {
          const ps = sceneSim.farmPlots[i];
          const ripe = ps.growth >= 0.85;
          return {
            kind: 'plot', plotIdx: i, ripe, id: 'harvest_crop',
            label: ripe
              ? (isOcean ? '藻园熟收' : '庄园丰收抢收')
              : (isOcean ? `藻园 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）` : `田块 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）`),
            desc: ripe
              ? (isOcean ? '巨藻与贝类已饱满成熟！点击立即采收丰厚藻贝粮产。' : '庄园作物已饱满成熟！点击立即收割丰厚粮产。')
              : (isOcean ? '藻园正在茁壮生长，点击也可提前采收少量藻贝。' : '庄园作物茁壮生长中，点击也可提前收割少量粮产。'),
            x: p.cx, y: p.cy
          };
        }
      }
    } else if (activeZone === 'citadel') {
      const L = getSubLayout('citadel', isOcean);
      const shipCount = ((lastView && lastView.tradeCount > 0) || (b.grand_port || 0) >= 2) ? 2 : 1;

      for (let i = 0; i < shipCount; i++) {
        const sh = sceneSim.ships[i];
        if (Math.hypot(wx - sh.x, wy - (sh.y - 4)) <= 26) {
          return {
            kind: 'action', id: 'dispatch_port', shipIdx: i,
            label: isOcean ? '催发深海重钢货艇' : '催发帝国远洋货轮',
            desc: isOcean ? '顺流催发深海重钢货运艇，立刻结算一笔洋流商贸铭币收益！' : '鸣笛催发帝国大港铁首货轮，立刻结算一笔商路铸币收益！',
            x: sh.x, y: sh.y - 4
          };
        }
      }
      if (Math.hypot(wx - L.fortressPos[0], wy - (L.fortressPos[1] - 18)) <= 32) {
        return {
          kind: 'action', id: 'drill_legion',
          tag: isOcean ? '深海钢堡' : '铁壁要塞',
          label: isOcean ? '钢甲卫团演武' : '铁甲军团演武',
          desc: isOcean ? '检阅演练深海钢甲卫团：30 秒内全军战力 +15%！' : '检阅演练帝国铁甲军团：30 秒内全军战力 +15%！',
          x: L.fortressPos[0], y: L.fortressPos[1] - 16
        };
      }
      if (Math.hypot(wx - L.portPos[0], wy - (L.portPos[1] - 14)) <= 32) {
        return {
          kind: 'action', id: 'dispatch_port',
          tag: isOcean ? '洋流总港' : '帝国大港',
          label: isOcean ? '催发洋流总港' : '催发帝国大港',
          desc: isOcean ? '调度洋流总港货运航线，立即结算一笔深海铭币商贸收益！' : '调度帝国大港远洋货轮，立即结算一笔帝国铸币商贸收益！',
          x: L.portPos[0], y: L.portPos[1] - 14
        };
      }
      if (Math.hypot(wx - L.provincePos[0], wy - (L.provincePos[1] - 8)) <= 30) {
        return {
          kind: 'action', id: 'inspect_province',
          tag: isOcean ? '三海省经略' : '三行省经略',
          meta: '点击打开帝政与行省经略面板',
          label: isOcean ? '检视三海省军情' : '检视三行省军情',
          desc: isOcean ? '调阅周边三海省海防与归附进度，收获深海博物学并定位海省面板！' : '调阅周边三行省边防与归附进度，收获学院科学并定位行省面板！',
          x: L.provincePos[0], y: L.provincePos[1] - 8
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
    const prevZ = ovLayout.zones[activeZone] || ovLayout.zones.capital;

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
      spawnFxBurst(activeZone, v.x, v.y - 12, ['#fef08a', '#38bdf8', '#ffffff'], 6, { shape: 'star', spdMin: 14, spdSpan: 22, vyBias: -20, grav: 24 });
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
      spawnFxBurst('estate', hit.x, hit.y, isOcean ? ['#5eead4', '#a78bfa', '#ccfbf1'] : ['#86efac', '#fef08a', '#fb7185'], 9);
      if (callbacks.onZoneAction) callbacks.onZoneAction('estate', 'clear_pest', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'plot') {
      const ps = sceneSim.farmPlots[hit.plotIdx];
      ps.harvestFlash = 0.35;
      if (hit.ripe) ps.growth = 0.14;
      else ps.growth = Math.max(0.1, ps.growth - 0.15);
      spawnFxBurst('estate', hit.x, hit.y,
        isOcean ? ['#5eead4', '#ccfbf1', '#84cc16'] : ['#facc15', '#fef08a', '#4ade80'],
        hit.ripe ? 10 : 6);
      if (callbacks.onZoneAction) callbacks.onZoneAction('estate', 'harvest_crop', { plotId: ps.id, ripe: !!hit.ripe, x: hit.x, y: hit.y });
      return;
    }

    // 专属动作光效与粒子反馈
    if (hit.id === 'inspect_wonder') {
      sceneSim.wonderPulse = 1.25;
      spawnRipple('capital', hit.x, hit.y + 8, isOcean ? '#67e8f9' : '#fef08a');
      spawnFxBurst('capital', hit.x, hit.y - 4, isOcean ? ['#67e8f9', '#bae6fd', '#ffffff'] : ['#fef08a', '#fbbf24', '#ffffff'], 12, { shape: 'star', vyBias: -24, grav: 6 });
    } else if (hit.id === 'collect_mint') {
      sceneSim.mintFlash = 0.55;
      spawnFxBurst('capital', hit.x, hit.y - 6, isOcean ? ['#67e8f9', '#fef9c3', '#ffffff'] : ['#fde047', '#f59e0b', '#ffffff'], 9, { shape: 'star', vyBias: -20, grav: 12 });
    } else if (hit.id === 'press_books') {
      sceneSim.pressFlash = 0.65;
      spawnFxBurst(activeZone, hit.x, hit.y - 6, isOcean ? ['#67e8f9', '#bae6fd', '#ffffff'] : ['#99f6e4', '#fef08a', '#ffffff'], 9, { shape: 'star', vyBias: -20, grav: 10 });
    } else if (hit.id === 'stoke_blast') {
      sceneSim.furnaceFlare = 0.95;
      spawnFxBurst('steelworks', hit.x, hit.y - 6, isOcean ? ['#38bdf8', '#fef9c3', '#67e8f9'] : ['#fef08a', '#fb923c', '#ffffff'], 12, { vyBias: -26, grav: isOcean ? -6 : 24 });
    } else if (hit.id === 'mine_iron_coal') {
      sceneSim.oreFlash = 0.45;
      spawnFxBurst('steelworks', hit.x, hit.y, isOcean ? ['#38bdf8', '#fb923c', '#fef08a'] : ['#fb923c', '#cbd5e1', '#fef08a'], 10);
    } else if (hit.id === 'pour_cement') {
      sceneSim.cementFlash = 0.55;
      spawnFxBurst('steelworks', hit.x, hit.y - 4, isOcean ? ['#67e8f9', '#cbd5e1', '#ffffff'] : ['#e2e8f0', '#94a3b8', '#fef08a'], 9, { vyBias: -20 });
    } else if (hit.id === 'observe_stars') {
      sceneSim.obsFlash = 0.85;
      spawnRipple('academy', hit.x, hit.y + 4, '#7dd3fc');
      spawnFxBurst('academy', hit.x, hit.y - 8, ['#7dd3fc', '#e0f2fe', '#fef08a'], 12, { shape: 'star', vyBias: -24, grav: 6 });
    } else if (hit.id === 'debate_academy') {
      sceneSim.academyFlash = 0.65;
      spawnFxBurst('academy', hit.x, hit.y - 6, ['#99f6e4', '#bae6fd', '#fef08a'], 9, { shape: 'star', vyBias: -20, grav: 10 });
    } else if (hit.id === 'toggle_mill_wheel') {
      sceneSim.millFlash = 0.70;
      spawnFxBurst('estate', hit.x, hit.y, ['#38bdf8', '#bae6fd', '#ffffff'], 11, { vyBias: -20 });
      spawnRipple('estate', hit.x - 10, hit.y, '#bae6fd');
    } else if (hit.id === 'check_silo') {
      sceneSim.siloFlash = 0.45;
      spawnFxBurst('estate', hit.x, hit.y - 6, isOcean ? ['#67e8f9', '#e0f2fe', '#ffffff'] : ['#fef08a', '#facc15', '#ffffff'], 8, { shape: 'star', vyBias: -16, grav: 12 });
    } else if (hit.id === 'drill_legion') {
      sceneSim.drillFlash = 0.65;
      spawnFxBurst('citadel', hit.x, hit.y - 6, isOcean ? ['#38bdf8', '#fecdd3', '#ffffff'] : ['#fb7185', '#fde047', '#ffffff'], 10, { shape: 'star', vyBias: -20 });
    } else if (hit.id === 'dispatch_port') {
      sceneSim.portFlash = 0.55;
      const sh = sceneSim.ships[hit.shipIdx || 0];
      if (sh) { sh.pause = 0; sh.boost = 3.5; }
      spawnRipple('citadel', hit.x, hit.y + 4, isOcean ? '#67e8f9' : '#e0f2fe');
      spawnFxBurst('citadel', hit.x, hit.y - 4, ['#fde047', '#fef9c3', '#ffffff'], 10, { shape: 'star', vyBias: -20, grav: 10 });
    } else if (hit.id === 'inspect_province') {
      sceneSim.provinceFlash = 0.65;
      spawnFxBurst('citadel', hit.x, hit.y - 6, isOcean ? ['#67e8f9', '#fde047', '#ffffff'] : ['#fde047', '#99f6e4', '#ffffff'], 9, { shape: 'star', vyBias: -18, grav: 8 });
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
          pest: '清除藻害', plot: '潮汐藻园', action: '海国交互'
        } : {
          zone: '帝国区入口', locked_zone: '待开辟区域', raid: '紧急防卫', villager: '族人互动',
          pest: '庄园除害', plot: '铁犁庄园', action: '帝国交互'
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
    const profile = lastView && lastView.profile;
    const ovLayout = getOverviewLayout(profile);
    return (DATA && DATA.ZONES ? DATA.ZONES : []).map(z => {
      const lz = ovLayout && ovLayout.zones && ovLayout.zones[z.id];
      return {
        id: z.id,
        defaultName: z.defaultName,
        oceanName: z.oceanName,
        overviewPos: lz ? [lz.x, lz.y] : z.overviewPos.slice(),
        hotspotR: lz ? (lz.r || z.hotspotR) : z.hotspotR,
        hint: z.hint
      };
    });
  }

  function getActiveZone() {
    return activeZone;
  }

  function spawnInteractiveHint(zoneId, text, color, wx, wy) {
    const targetZone = zoneId || activeZone;
    // 允许在学院点击印书坊(press_books 回调传 'capital')时于当前子场景显示飘字
    const crossPressOk = (targetZone === 'capital' && activeZone === 'academy' && typeof wx === 'number');
    if (targetZone !== activeZone && activeZone !== 'overview' && !crossPressOk) return;
    let x = typeof wx === 'number' ? wx : 208;
    let y = typeof wy === 'number' ? wy : 104;
    if (typeof wx !== 'number') {
      if (pointerWorld.inside) {
        x = pointerWorld.x;
        y = pointerWorld.y - 10;
      } else if (activeZone === 'overview' && zoneId) {
        const ovLayout = getOverviewLayout(lastView && lastView.profile);
        const lz = ovLayout && ovLayout.zones && ovLayout.zones[zoneId];
        if (lz) {
          x = lz.x;
          y = lz.y - 14;
        }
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
    if (kind === 'pest' || (zoneId === 'estate' && !kind)) {
      sceneSim.farmPest.active = true;
      sceneSim.farmPest.plotIdx = 0;
      sceneSim.farmPest.timer = 30;
    } else if (kind === 'ripe') {
      for (const p of sceneSim.farmPlots) p.growth = 1.0;
    } else if (kind === 'ship' || zoneId === 'citadel') {
      sceneSim.ships[0].u = 0.44;
      sceneSim.ships[0].pause = 4.0;
    } else if (kind === 'ore' || zoneId === 'steelworks') {
      sceneSim.oreFlash = 1.2;
    }
    return true;
  }

  function getDebugInfo() {
    const activePlots = getEstateActivePlots(lastState);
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
      renderedBuildingSprites: lastRenderedBuildingSprites.slice(),
      seasonWeights: computeSeasonWeights(lastView),
      cam: { ...cam },
      overviewVillagerCount: overviewVillagers.length,
      overviewVillagerRoutes: overviewVillagers.map(v => v.routeZone),
      subVillagerCounts: Object.fromEntries(Object.entries(subVillagers).map(([k, v]) => [k, v.length])),
      estateActivePlots: activePlots,
      estateRipeCount: sceneSim.farmPlots.slice(0, activePlots).filter(p => p.growth >= 0.85).length,
      dynamics: {
        farmPest: sceneSim.farmPest.active,
        shipPos: [Math.round(sceneSim.ships[0].x), Math.round(sceneSim.ships[0].y)]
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

    // 预加载全部 v3 新增动态精灵（舰船/商车/袭扰/害虫/生态飞鸟与鱼群水母），首帧零延迟
    for (let i = 0; i < PRELOAD_SPRITE_KEYS.length; i++) {
      getImageByKey(PRELOAD_SPRITE_KEYS[i]);
    }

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
    displayCtx.fillStyle = (viewData && viewData.profile && viewData.profile.isAquatic) ? '#0a2538' : '#1e293b';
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

  window.STARFIRE_IRON_SCENE = {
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
    IRON_LAYOUTS
  };
})();
