// 星火 Sim Core V2 · 时代注册表（含 Era 4+ 扩展槽位）、区域、资源、成品、岗位与四季天气
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.resources = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // =========================================================================
  // 1. 时代注册表（Era 1–3 完整实装 + Era 4–7 扩展槽位）
  // =========================================================================
  const ERAS = {
    1: {
      id: 1, key: 'stone', implemented: true,
      name: '石器时代', oceanName: '浅礁石器时代',
      title: '石器聚落', oceanTitle: '浅礁聚落',
      subtitle: '打制石器、可控用火、备冬储粮与青铜配比试炼',
      oceanSubtitle: '磨刃引泉、藻贝封藏与热泉铜锡试炼',
      foodPerPop: 0.78,
      globalBaseCap: 1.42,
      spatialLayer: 'capital',
      acts: {
        land: [
          { act: 1, title: '第一幕 · 原始求生', subtitle: '奥杜威石器、可控用火、定居茅舍与原始农耕' },
          { act: 2, title: '第二幕 · 定居与备冬', subtitle: '干栏仓储、熏干备冬、器作工坊与哨望防御' },
          { act: 3, title: '第三幕 · 铜冶探索与青铜曙光', subtitle: '红铜冷锻、孔雀石高温陶窑还原与合范铸铜' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 浅礁求生', subtitle: '礁骨打制、热泉温槽、定居岩穴与藻贝养殖' },
          { act: 2, title: '第二幕 · 定礁与封藏', subtitle: '冷流礁窖、盐封储鲜、深海工室与珊瑚哨阵' },
          { act: 3, title: '第三幕 · 热泉铜冶与青铜曙光', subtitle: '自然铜冷锻、热泉高压熔腔与深海青铜试炼' }
        ]
      }
    },
    2: {
      id: 2, key: 'bronze', implemented: true,
      name: '青铜时代', oceanName: '深海青铜时代',
      title: '青铜城邦', oceanTitle: '深海礁邦',
      subtitle: '铜锡合铸、成文法典、严守恒商路与块炼海绵铁',
      oceanSubtitle: '热泉合铸、成文法典、洋流商路与裂谷海绵铁',
      foodPerPop: 0.88,
      globalBaseCap: 1.65,
      spatialLayer: 'continent',
      acts: {
        land: [
          { act: 1, title: '第一幕 · 铜锡合铸与城邦筑基', subtitle: '锡石勘探、双釜青铜、楔形文字与铸币税率' },
          { act: 2, title: '第二幕 · 法典商路与列邦经略', subtitle: '成文法典、河港商栈、青铜甲兵与列邦外交' },
          { act: 3, title: '第三幕 · 陨铁试炼与锻铁黎明', subtitle: '陨铁初探、鼓风提温、块炼海绵铁与渗碳淬火' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 热泉合铸与礁邦筑基', subtitle: '海岭探锡、双腔压铸、玄武铭板与珠贝铸币' },
          { act: 2, title: '第二幕 · 法典商路与邻礁经略', subtitle: '礁邦法典、洋流商栈、礁甲军制与暗流外交' },
          { act: 3, title: '第三幕 · 陨铁试炼与淬铁黎明', subtitle: '深海陨铁、裂谷增压、热腔海绵铁与锻压排渣' }
        ]
      }
    },
    3: {
      id: 3, key: 'iron', implemented: true,
      name: '铁器时代', oceanName: '裂谷铁器时代',
      title: '铁器帝国', oceanTitle: '裂谷海国',
      subtitle: '双轴鼓风高炉、优先级动力网格、三省一统与蒸汽初鸣',
      oceanSubtitle: '双轴热泉高炉、潮汐动力网格、三海省一统与动力初鸣',
      foodPerPop: 0.94,
      globalBaseCap: 1.95,
      spatialLayer: 'planet',
      acts: {
        land: [
          { act: 1, title: '第一幕 · 铁煤开掘与水排高炉', subtitle: '锻铁铁砧、深层煤炭、排水矿道与双轴高炉' },
          { act: 2, title: '第二幕 · 坩埚精钢与博学学院', subtitle: '高碳精钢、水轮动力网格、活字印刷与帝国学院' },
          { act: 3, title: '第三幕 · 焦炭炼钢与蒸汽黎明', subtitle: '焦炭炼钢、高压钢缸、实验锅炉与临界星火协议' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 铁砂硫碳与热泉高炉', subtitle: '裂谷熟铁、热泉硫碳、螺旋矿道与双轴热泉高炉' },
          { act: 2, title: '第二幕 · 合金钢与博物总院', subtitle: '坩埚合金钢、潮汐动力网格、声纹铭印与深海博物院' },
          { act: 3, title: '第三幕 · 硫碳精炼与动力黎明', subtitle: '高纯硫碳、耐压合金缸、热泉涡轮与临界星火协议' }
        ]
      }
    }
  };

  // Era 4–7 架构预留扩展槽位（零剧透：implemented === false 时绝不出现在任何快照中）
  const FUTURE_ERA_SLOTS = {
    4: { id: 4, key: 'industrial', implemented: false, name: '蒸汽与电气工业', oceanName: '深海超压工业', spatialLayer: 'planet', prestigeNode: null },
    5: { id: 5, key: 'orbital', implemented: false, name: '信息与近地轨道', oceanName: '深海轨道宇航', spatialLayer: 'orbit', prestigeNode: null },
    6: { id: 6, key: 'interplanetary', implemented: false, name: '深空与行星改造', oceanName: '星海行星改造', spatialLayer: 'system', prestigeNode: 'T2_BIOSEED' },
    7: { id: 7, key: 'dyson', implemented: false, name: '戴森巨构与星火跃迁', oceanName: '戴森巨构与跃迁', spatialLayer: 'dyson', prestigeNode: 'T3_SINGULARITY' }
  };

  // =========================================================================
  // 2. 六大连贯场景区域（与 computeVisualSnapshot 三阶段生长 0/1/2 对齐）
  // =========================================================================
  const ZONES = [
    {
      id: 'center', unlockTech: null,
      eraNames: {
        1: { land: '中心聚落', ocean: '浅礁营地' },
        2: { land: '城邦王庭', ocean: '礁邦王庭' },
        3: { land: '帝国王都', ocean: '裂谷帝都' }
      }
    },
    {
      id: 'industry', unlockTech: null,
      eraNames: {
        1: { land: '工坊林区', ocean: '巨藻工区' },
        2: { land: '青铜铸坊', ocean: '热泉铸区' },
        3: { land: '钢铁工区', ocean: '裂谷熔铸区' }
      }
    },
    {
      id: 'river', unlockTech: 'club',
      eraNames: {
        1: { land: '河岸猎场', ocean: '洋流海沟' },
        2: { land: '河港商栈', ocean: '洋流商栈' },
        3: { land: '铁壁要塞', ocean: '深海钢堡' }
      }
    },
    {
      id: 'quarry', unlockTech: 'bone_tools',
      eraNames: {
        1: { land: '矿崖石场', ocean: '玄武岩崖' },
        2: { land: '铜锡矿堡', ocean: '海岭矿堡' },
        3: { land: '深井矿区', ocean: '裂谷矿带' }
      }
    },
    {
      id: 'farm', unlockTech: 'farming',
      eraNames: {
        1: { land: '农田沃土', ocean: '潮汐礁坪' },
        2: { land: '灌溉良田', ocean: '潮汐藻庄' },
        3: { land: '水车庄园', ocean: '潮汐藻园' }
      }
    },
    {
      id: 'academy', unlockTech: 'imperial_academy',
      eraNames: {
        1: { land: '帝国学院', ocean: '深海博物院' },
        2: { land: '帝国学院', ocean: '深海博物院' },
        3: { land: '帝国学院', ocean: '深海博物院' }
      }
    }
  ];

  // =========================================================================
  // 3. 11 项基础资源（含 Era 1 玩具 1A「耐储干粮/菌丝养分 rations」）+ 7 项成品
  // =========================================================================
  const BASE_RESOURCES = [
    {
      id: 'food', era: 1, defaultName: '粮食', oceanName: '藻贝粮产', fungiName: '新鲜养料',
      desc: '维系全文明人口生存与繁衍的新鲜食源，易随高温季节腐败。',
      oceanDesc: '维系全海国人口生存与繁衍的新鲜藻贝，随暖流期产生损耗。',
      baseCap: 160, initialUnlocked: true, tradeable: true,
      marketBuy: 1.60, marketSell: 0.40, routeVol: 2.8
    },
    {
      id: 'rations', era: 1, defaultName: '耐储干粮', oceanName: '盐封鲜储', fungiName: '菌丝养分',
      desc: '经熏干储备的零腐败耐储口粮，冬季或粮荒时自动优先顶替消耗防止饥荒。',
      oceanDesc: '经冷流盐封的零损耗耐储藻贝，寒流或粮荒时自动优先顶替防饥荒。',
      fungiDesc: '由菌床将富余原材腐解而成的零腐败浓缩养分，全天候稳固族群补给。',
      baseCap: 100, initialUnlocked: false, unlockTech: 'drying_smoke', tradeable: false
    },
    {
      id: 'lumber', era: 1, defaultName: '木材', oceanName: '巨藻韧木',
      desc: '基础建材与早期燃料，贯穿三个时代的城建、干粮加工与冶炼。',
      oceanDesc: '高密硬化深海巨藻茎柱，贯穿三个时代的深海营建与配材。',
      baseCap: 130, initialUnlocked: true, tradeable: true,
      marketBuy: 1.80, marketSell: 0.45, routeVol: 2.4
    },
    {
      id: 'stone', era: 1, defaultName: '石料', oceanName: '玄武礁石',
      desc: '坚硬岩块，用于建筑地基、砖石水泥、光学玻璃与宏伟奇观。',
      oceanDesc: '深海玄武岩壁开采的厚重礁石，用于建筑基盘、玄武砖与晶镜。',
      baseCap: 110, initialUnlocked: false, unlockTech: 'bone_tools', tradeable: true,
      marketBuy: 2.10, marketSell: 0.52, routeVol: 2.0
    },
    {
      id: 'furs', era: 1, defaultName: '毛皮', oceanName: '海兽韧皮',
      desc: '渔猎营棚与驯化畜栏产出的柔韧兽皮，用于纺织绳网、帆布与礼仪。',
      oceanDesc: '深海捕捞与海兽养殖产出的致密韧皮，用于编织藻网与藻锦。',
      baseCap: 85, initialUnlocked: false, unlockTech: 'cordage', tradeable: true,
      marketBuy: 2.40, marketSell: 0.60, routeVol: 1.7
    },
    {
      id: 'knowledge', era: 1, defaultName: '知识', oceanName: '潮汐铭典',
      desc: '从日晷历法演进至泥板典籍与学院科学，驱动连贯科技突破。',
      oceanDesc: '从潮汐石标演进至玄武铭典与深海博物学，驱动连贯科技突破。',
      baseCap: 80, initialUnlocked: false, unlockTech: 'sundial', tradeable: false
    },
    {
      id: 'copper', era: 1, defaultName: '铜矿', oceanName: '热泉铜矿',
      desc: '红铜与青铜冶金之源，由金属矿井与矿工开采。',
      oceanDesc: '海底热泉析出的富铜矿脉，深海红铜与青铜冶金之源。',
      baseCap: 75, initialUnlocked: false, unlockTech: 'prospecting', tradeable: true,
      marketBuy: 3.40, marketSell: 0.85, routeVol: 1.35
    },
    {
      id: 'tin', era: 2, defaultName: '锡矿', oceanName: '海岭锡砂',
      desc: '青铜时代关键伴生矿，与铜矿熔铸青铜锭。',
      oceanDesc: '海底海岭沉积的稀有锡砂，与热泉铜矿压铸深海青铜锭。',
      baseCap: 95, initialUnlocked: false, unlockTech: 'tin_prospecting', tradeable: true,
      marketBuy: 4.20, marketSell: 1.05, routeVol: 1.05
    },
    {
      id: 'gold', era: 2, defaultName: '金币国库', oceanName: '珠贝国库',
      desc: '城邦与帝国通用货币，源自税收、财官与出口商路，用于商贸、募军与并购。',
      oceanDesc: '礁邦与海国通用珠贝铭币，源自税收、铭币财官与洋流商路。',
      baseCap: 280, initialUnlocked: false, unlockTech: 'coinage', tradeable: false
    },
    {
      id: 'iron_ore', era: 3, defaultName: '铁矿', oceanName: '裂谷铁砂',
      desc: '铁器时代主矿，产自深井金属矿，可由有燃料的双轴高炉增幅。',
      oceanDesc: '深海黑烟囱裂谷沉积的富铁矿砂，可由供能的双轴热泉高炉增幅。',
      baseCap: 160, initialUnlocked: false, unlockTech: 'bloomery_iron', tradeable: true,
      marketBuy: 3.20, marketSell: 0.80, routeVol: 1.6
    },
    {
      id: 'coal', era: 3, defaultName: '煤炭', oceanName: '热泉硫碳',
      desc: '高热值能源与炼钢还原剂，驱动双轴高炉炼钢、光学玻璃与蒸汽锅炉。',
      oceanDesc: '深海热泉裂隙沉积的高能硫碳矿团，驱动热泉高炉、晶镜与超压涡轮。',
      baseCap: 140, initialUnlocked: false, unlockTech: 'coal_prospecting', tradeable: true,
      marketBuy: 3.80, marketSell: 0.95, routeVol: 1.4
    }
  ];

  // 7 项手工与工业成品（无上限；严格按 upgradeTech 换代名称，不按 era 偷跑）
  const CRAFT_RESOURCES = [
    {
      id: 'tools', era: 1, unlockTech: 'workshop_tech', workerJob: 'artisan',
      recipe: { lumber: 18, stone: 22 },
      eraNames: {
        1: { land: '石器骨具', ocean: '骨礁工具' },
        2: { land: '青铜农具件', ocean: '青铜礁具' },
        3: { land: '精铁工具', ocean: '精钢礁具' }
      },
      upgradeTechs: { 2: 'bronze_plough', 3: 'bloomery_iron' }
    },
    {
      id: 'fabric', era: 1, unlockTech: 'cordage', workerJob: 'artisan',
      recipe: { lumber: 14, furs: 14 },
      eraNames: {
        1: { land: '绳网织物', ocean: '海藻绳网' },
        2: { land: '精纺织物', ocean: '发光藻锦' },
        3: { land: '工业帆布', ocean: '钢丝藻网' }
      },
      upgradeTechs: { 2: 'loom_weaving', 3: 'grand_harbor_tech' }
    },
    {
      id: 'masonry', era: 1, unlockTech: 'pottery', workerJob: 'artisan',
      recipe: { stone: 28, lumber: 10 },
      eraNames: {
        1: { land: '陶砖石坯', ocean: '礁泥石坯' },
        2: { land: '烧制砖石', ocean: '凝结玄武砖' },
        3: { land: '灰浆水泥', ocean: '火山灰水泥' }
      },
      upgradeTechs: { 2: 'brick_firing', 3: 'pozzolan_cement' }
    },
    {
      id: 'bronze', era: 2, unlockTech: 'bronze_smelting', workerJob: 'smelter',
      recipe: { copper: 10, tin: 6, lumber: 4 },
      eraNames: {
        1: { land: '青铜锭', ocean: '深海青铜锭' },
        2: { land: '青铜锭', ocean: '深海青铜锭' },
        3: { land: '青铜锭', ocean: '深海青铜锭' }
      }
    },
    {
      id: 'iron', era: 3, unlockTech: 'bloomery_iron', workerJob: 'smelter',
      recipe: { iron_ore: 14, lumber: 4 },
      eraNames: {
        1: { land: '熟铁锭', ocean: '淬海熟铁' },
        2: { land: '熟铁锭', ocean: '淬海熟铁' },
        3: { land: '熟铁锭', ocean: '淬海熟铁' }
      }
    },
    {
      id: 'steel', era: 3, unlockTech: 'steel_carburizing', workerJob: 'smelter',
      // 彻底修复旧版 44 铁矿 + 6 煤的 25× 离谱手工价：应急手工价约高炉的 ~2.5×，合理可用且不取代高炉主力！
      recipe: { iron_ore: 5, coal: 1.5 },
      manualOnly: true,
      eraNames: {
        1: { land: '精钢锭', ocean: '深海合金钢' },
        2: { land: '精钢锭', ocean: '深海合金钢' },
        3: { land: '精钢锭', ocean: '深海合金钢' }
      }
    },
    {
      id: 'glass', era: 3, unlockTech: 'glass_blowing', workerJob: 'artisan',
      recipe: { stone: 20, coal: 4 },
      eraNames: {
        1: { land: '光学玻璃', ocean: '热泉晶镜' },
        2: { land: '光学玻璃', ocean: '热泉晶镜' },
        3: { land: '光学玻璃', ocean: '热泉晶镜' }
      }
    }
  ];

  // =========================================================================
  // 4. 10 项岗位（含生态类群风味命名）
  // =========================================================================
  const JOBS = [
    {
      id: 'farmer', uncapped: true, unlockTech: null,
      defaultName: '农夫', oceanName: '藻农', fungiName: '菌床培员', carnivoreName: '围猎牧手',
      desc: '采集并耕作食源供养全族（新人口默认补位岗位）。',
      oceanDesc: '照料潮汐藻贝田培育巨藻与贝肉（新人口默认补位岗位）。'
    },
    {
      id: 'lumberjack', uncapped: true, unlockTech: 'stone_axe',
      defaultName: '林木工', oceanName: '巨藻采工',
      desc: '采伐建材供给建房、器作与冶炼燃料。',
      oceanDesc: '收割高密巨藻韧木供给深海营建与配材。'
    },
    {
      id: 'quarry', uncapped: true, unlockTech: 'quarrying',
      defaultName: '石工', oceanName: '采礁工',
      desc: '开凿岩层产出石料，支撑砖石水泥、玻璃与奇观基座。',
      oceanDesc: '采掘玄武岩壁产出礁石，支撑玄武砖水泥、晶镜与奇观基盘。'
    },
    {
      id: 'miner', uncapped: true, unlockTech: 'prospecting',
      defaultName: '金属矿工', oceanName: '热泉矿员',
      desc: '开采铜矿；解锁探锡后同步采锡；步入铁器后同步采掘铁矿。',
      oceanDesc: '采掘热泉铜矿；解锁海岭探锡后同步采锡砂；步入铁器后同步采裂谷铁砂。'
    },
    {
      id: 'coal_miner', uncapped: true, unlockTech: 'coal_prospecting',
      defaultName: '煤矿工', oceanName: '硫碳矿员',
      desc: '在煤矿竖井采掘高能煤炭，供给双轴高炉炼钢与蒸汽锅炉。',
      oceanDesc: '在热泉裂隙井采掘高能硫碳，供给双轴热泉高炉与超压涡轮。'
    },
    {
      id: 'smelter', uncapped: false, unlockTech: 'bronze_smelting',
      defaultName: '冶铸炉工', oceanName: '热泉炉师',
      desc: '熔铸青铜锭与熟铁锭，并降低双轴高炉燃料损耗、提升精钢产出效率。',
      oceanDesc: '压铸深海青铜与淬海熟铁，并降低双轴热泉高炉能耗、提升合金钢效率。'
    },
    {
      id: 'artisan', uncapped: false, unlockTech: 'workshop_tech',
      defaultName: '百工匠师', oceanName: '深海工匠',
      desc: '按并联配额消耗原料自动制造工具、织物、砖石水泥与光学玻璃。',
      oceanDesc: '按并联配额消耗原料自动制造礁具、藻网、玄武砖水泥与热泉晶镜。'
    },
    {
      id: 'banker', uncapped: false, unlockTech: 'coinage',
      defaultName: '司库财官', oceanName: '铭币财官',
      desc: '统筹税账与国库出纳，每位提升税收 +8% 并自产金币（饥荒时税收加成失效）。',
      oceanDesc: '统筹珠贝铭币与商税账目，每位提升税收 +8% 并自产珠贝（缺粮时失效）。'
    },
    {
      id: 'scholar', uncapped: false, unlockTech: 'oral_tradition',
      defaultName: '学者', oceanName: '铭典学者',
      desc: '钻研历法、典籍与格物科学，推动科技树稳步前进。',
      oceanDesc: '钻研潮汐铭典与深海博物学，推动科技树稳步前进。'
    },
    {
      id: 'soldier', uncapped: false, unlockTech: 'watchtower_tech',
      defaultName: '常备卫兵', oceanName: '礁甲卫士',
      eraNames: {
        1: { land: '部落守卫', ocean: '珊瑚守卫' },
        2: { land: '青铜甲兵', ocean: '礁甲卫士' },
        3: { land: '铁甲军团', ocean: '钢甲卫团' }
      },
      desc: '防卫袭扰、探路巡查，并在后期经略邻邦与整合行省（每名扣 0.42% 士气）。',
      oceanDesc: '守卫礁城、海沟探路，并在后期经略邻礁与整合海省（每名扣 0.42% 士气）。'
    }
  ];

  // =========================================================================
  // 5. 四季、潮汐与天气（含温度腐败率与枯丰季发电系数）
  // =========================================================================
  const DAYS_PER_SEASON = 20;
  const SECONDS_PER_DAY = 4.5;
  const SECONDS_PER_SEASON = DAYS_PER_SEASON * SECONDS_PER_DAY; // 90s/季，360s/年
  const SECONDS_PER_CYCLE_DAY = 60.0; // 昼夜循环周期

  const SEASONS = [
    { id: 'spring', name: '春', oceanName: '春潮', foodMult: 1.06, spoilMult: 0.90, hydroMult: 1.05, winterCold: false, summerHeat: false },
    { id: 'summer', name: '夏', oceanName: '暖流季', foodMult: 1.00, spoilMult: 1.65, hydroMult: 1.00, winterCold: false, summerHeat: true },
    { id: 'autumn', name: '秋', oceanName: '丰潮', foodMult: 1.10, spoilMult: 0.95, hydroMult: 1.00, winterCold: false, summerHeat: false },
    { id: 'winter', name: '冬', oceanName: '寒流季', foodMult: 0.68, spoilMult: 0.30, hydroMult: 0.78, winterCold: true, summerHeat: false }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   name: '晴朗', oceanName: '澄澈洋流', prodMult: 1.02, moraleMod: 2,  isSunny: true,  isWet: false, isCold: false, isDrought: false },
    cloudy:  { id: 'cloudy',  name: '多云', oceanName: '平缓暗流', prodMult: 1.00, moraleMod: 0,  isSunny: false, isWet: false, isCold: false, isDrought: false },
    rain:    { id: 'rain',    name: '阴雨', oceanName: '浊流涌动', prodMult: 0.96, moraleMod: -2, isSunny: false, isWet: true,  isCold: false, isDrought: false },
    storm:   { id: 'storm',   name: '暴风雨', oceanName: '深海强流', prodMult: 0.90, moraleMod: -4, isSunny: false, isWet: true,  isCold: false, isDrought: false },
    drought: { id: 'drought', name: '干旱', oceanName: '贫营养流', prodMult: 0.95, moraleMod: -2, isSunny: true,  isWet: false, isCold: false, isDrought: true },
    snow:    { id: 'snow',    name: '霜雪', oceanName: '深海寒涌', prodMult: 0.92, moraleMod: -3, isSunny: false, isWet: false, isCold: true,  isDrought: false }
  };

  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));

  function getResName(resId, profile) {
    const isAq = !!(profile && profile.isAquatic);
    const isFungi = !!(profile && profile.cladeRuleId === 'fungi_compost');
    const b = BASE_RES_BY_ID[resId];
    if (b) {
      if (isFungi && b.fungiName && !isAq) return b.fungiName;
      return isAq ? b.oceanName : b.defaultName;
    }
    const c = CRAFT_RES_BY_ID[resId];
    if (c) return isAq ? c.eraNames[1].ocean : c.eraNames[1].land;
    return resId;
  }

  function getCraftTier(craftId, techs) {
    const def = CRAFT_RES_BY_ID[craftId];
    if (!def) return 1;
    if (def.upgradeTechs) {
      if (def.upgradeTechs[3] && techs[def.upgradeTechs[3]]) return 3;
      if (def.upgradeTechs[2] && techs[def.upgradeTechs[2]]) return 2;
    }
    return 1;
  }

  function getCraftName(craftId, techs, profile) {
    const def = CRAFT_RES_BY_ID[craftId];
    if (!def) return craftId;
    const tier = getCraftTier(craftId, techs || {});
    const nm = def.eraNames[tier] || def.eraNames[1];
    return (profile && profile.isAquatic) ? nm.ocean : nm.land;
  }

  function getJobName(jobId, era, profile) {
    const def = JOB_BY_ID[jobId];
    if (!def) return jobId;
    const isAq = !!(profile && profile.isAquatic);
    if (def.eraNames) {
      const e = Math.max(1, Math.min(3, era || 1));
      const nm = def.eraNames[e] || def.eraNames[1];
      return isAq ? nm.ocean : nm.land;
    }
    if (jobId === 'farmer' && !isAq) {
      if (profile && profile.cladeRuleId === 'fungi_compost' && def.fungiName) return def.fungiName;
      if (profile && profile.cladeRuleId === 'carnivore_hunt' && def.carnivoreName) return def.carnivoreName;
    }
    return isAq ? def.oceanName : def.defaultName;
  }

  return {
    ERAS,
    FUTURE_ERA_SLOTS,
    ZONES,
    BASE_RESOURCES,
    CRAFT_RESOURCES,
    JOBS,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    SECONDS_PER_SEASON,
    SECONDS_PER_CYCLE_DAY,
    SEASONS,
    WEATHERS,
    BASE_RES_BY_ID,
    CRAFT_RES_BY_ID,
    JOB_BY_ID,
    ZONE_BY_ID,
    getResName,
    getCraftTier,
    getCraftName,
    getJobName
  };
});
