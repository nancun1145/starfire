// 星火 · 统一连贯文明演进（石器 → 青铜 → 铁器，永不清零、原地换代升级）核心数据表
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;

  // =========================================================================
  // 1. 三大连贯时代元数据（Era 1 石器 → Era 2 青铜 → Era 3 铁器）
  // =========================================================================
  const ERAS = {
    1: {
      id: 1,
      key: 'stone',
      name: '石器时代',
      oceanName: '浅礁石器时代',
      title: '石器聚落',
      oceanTitle: '浅礁聚落',
      subtitle: '打制石器、可控用火、原始农耕与青铜配比试炼',
      oceanSubtitle: '磨刃引泉、藻贝养殖与热泉铜锡试炼',
      badgeCls: 'bg-amber-100 text-amber-950 border-amber-400',
      foodPerPop: 0.78,
      acts: {
        land: [
          { act: 1, title: '第一幕 · 原始求生', subtitle: '奥杜威石器、可控用火、定居茅舍与原始农耕' },
          { act: 2, title: '第二幕 · 定居与器作', subtitle: '干栏仓储、器作工坊、快轮制陶与哨望防御' },
          { act: 3, title: '第三幕 · 铜冶探索与青铜曙光', subtitle: '红铜冷锻、孔雀石高温陶窑还原与锡铜配比试炼' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 浅礁求生', subtitle: '礁骨打制、热泉温槽、定居岩穴与藻贝养殖' },
          { act: 2, title: '第二幕 · 定礁与器作', subtitle: '冷流礁窖、深海工室、矿泥压坯与珊瑚哨阵' },
          { act: 3, title: '第三幕 · 铜冶探索与深海青铜曙光', subtitle: '自然铜冷锻、热泉高压熔腔与铜锡配比试炼' }
        ]
      }
    },
    2: {
      id: 2,
      key: 'bronze',
      name: '青铜时代',
      oceanName: '深海青铜时代',
      title: '青铜城邦',
      oceanTitle: '深海礁邦',
      subtitle: '铜锡合铸、成文法典、商路外交与块炼海绵铁',
      oceanSubtitle: '热泉合铸、成文法典、洋流商路与裂谷海绵铁',
      badgeCls: 'bg-emerald-100 text-emerald-950 border-emerald-400',
      foodPerPop: 0.88,
      acts: {
        land: [
          { act: 1, title: '第一幕 · 铜锡合铸与城邦筑基', subtitle: '锡石勘探、双釜青铜、楔形文字与吕底亚金币' },
          { act: 2, title: '第二幕 · 法典商路与列邦经略', subtitle: '《汉谟拉比法典》、腓尼基河港、甲兵与阿马尔奈外交' },
          { act: 3, title: '第三幕 · 陨铁试炼与锻铁黎明', subtitle: '陨铁初探、鼓风提温、块炼海绵铁与折叠锻打排渣' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 热泉合铸与礁邦筑基', subtitle: '海岭探锡、双腔压铸、玄武铭板与珠贝铸币' },
          { act: 2, title: '第二幕 · 法典商路与邻礁经略', subtitle: '礁邦法典、洋流商栈、礁甲军制与暗流外交' },
          { act: 3, title: '第三幕 · 陨铁试炼与淬铁黎明', subtitle: '深海陨铁、裂谷增压、热腔海绵铁与折叠锻压排渣' }
        ]
      }
    },
    3: {
      id: 3,
      key: 'iron',
      name: '铁器时代',
      oceanName: '裂谷铁器时代',
      title: '铁器帝国',
      oceanTitle: '裂谷海国',
      subtitle: '水排双轴高炉、机械动力网格、三省一统与蒸汽初鸣',
      oceanSubtitle: '双轴热泉高炉、潮汐动力网格、三海省一统与动力初鸣',
      badgeCls: 'bg-slate-200 text-slate-900 border-slate-400',
      foodPerPop: 0.94,
      acts: {
        land: [
          { act: 1, title: '第一幕 · 铁煤开掘与水排高炉', subtitle: '锻铁铁砧、深层煤炭、阿基米德矿道与汉代水排高炉' },
          { act: 2, title: '第二幕 · 坩埚精钢与博学学院', subtitle: '乌兹高碳钢、水轮传动、活字印刷与亚历山大博学学院' },
          { act: 3, title: '第三幕 · 焦炭炼钢与蒸汽工业黎明', subtitle: '达比焦炭炼铁、威尔金森高压钢缸、纽科门泵与瓦特蒸汽机' }
        ],
        ocean: [
          { act: 1, title: '第一幕 · 铁砂硫碳与双轴热泉高炉', subtitle: '裂谷熟铁、热泉硫碳、螺旋矿道与潮驱热泉高炉' },
          { act: 2, title: '第二幕 · 密封合金钢与博物总院', subtitle: '坩埚合金钢、潮汐传动、声纹铭印与深海博物总院' },
          { act: 3, title: '第三幕 · 硫碳精炼与深海动力黎明', subtitle: '高纯硫碳精炼、耐压合金钢缸与双级循环热泉动力机' }
        ]
      }
    }
  };

  // =========================================================================
  // 2. 六大连贯场景区域（随时代原地演化名称与底图，渐进解锁）
  // =========================================================================
  const ZONES = [
    {
      id: 'center',
      overviewPos: [208, 118],
      hotspotR: 35,
      unlockTech: null,
      eraNames: {
        1: { land: '中心聚落', ocean: '浅礁营地' },
        2: { land: '城邦王庭', ocean: '礁邦王庭' },
        3: { land: '帝国王都', ocean: '裂谷帝都' }
      },
      eraHints: {
        1: { land: '部落核心、住所、长老火塘、市集与奇观基址', ocean: '深海核心、礁穴居所、热泉议事礁与巨碑基址' },
        2: { land: '城邦中枢、夯砖民居、集市金库、剧场神庙与圣塔', ocean: '礁邦中枢、珊瑚民居、易货司库、圣殿与潮汐神殿' },
        3: { land: '帝国王都、石砌民宅、公寓、铸币厂与钢铁灯塔', ocean: '深海帝都、玄武礁居、钢骨礁厦、铭币署与观测穹顶' }
      }
    },
    {
      id: 'industry',
      overviewPos: [94, 70],
      hotspotR: 32,
      unlockTech: null,
      eraNames: {
        1: { land: '工坊林区', ocean: '巨藻工区' },
        2: { land: '青铜铸坊', ocean: '热泉铸区' },
        3: { land: '钢铁工区', ocean: '裂谷熔铸区' }
      },
      eraHints: {
        1: { land: '伐木营地、石器工坊、织布坊与高温陶窑', ocean: '巨藻采割棚、礁石工坊、藻网织室与热泉高温腔' },
        2: { land: '大型锯木厂、青铜铸坊、砖纺工坊与精纺染坊', ocean: '巨藻成材室、深海青铜铸室、热泉压砖与藻锦坊' },
        3: { land: '双轴鼓风高炉、精密机械工坊、玻璃工坊与蒸汽锅炉', ocean: '双轴热泉高炉、深海精密工室、晶镜熔室与超压涡轮' }
      }
    },
    {
      id: 'river',
      overviewPos: [322, 164],
      hotspotR: 32,
      unlockTech: 'club',
      eraNames: {
        1: { land: '河岸猎场', ocean: '洋流海沟' },
        2: { land: '河港商栈', ocean: '洋流商栈' },
        3: { land: '铁壁要塞', ocean: '深海钢堡' }
      },
      eraHints: {
        1: { land: '渔猎营棚、木栅哨塔与探路出发点', ocean: '洋流捕捞站、珊瑚哨塔与海沟探路点' },
        2: { land: '商船码头、被动商路、石墙兵营与密探行会', ocean: '洋流货运商栈、被动商路、礁甲军营与暗流情报坊' },
        3: { land: '帝国大港、铁甲要塞与周边三行省前线枢纽', ocean: '洋流总港、深海钢堡与周边三海省前线枢纽' }
      }
    },
    {
      id: 'quarry',
      overviewPos: [322, 68],
      hotspotR: 32,
      unlockTech: 'bone_tools',
      eraNames: {
        1: { land: '矿崖石场', ocean: '玄武岩崖' },
        2: { land: '铜锡矿堡', ocean: '海岭矿堡' },
        3: { land: '深井矿区', ocean: '裂谷矿带' }
      },
      eraHints: {
        1: { land: '采石坑、燧石开采与露天铜矿', ocean: '玄武采礁坑、黑曜采集与热泉铜矿口' },
        2: { land: '大型石矿场、铜锡双矿井与边塞矿防', ocean: '深海玄武采场、海岭铜锡矿与海岭警戒线' },
        3: { land: '深井金属矿、煤矿竖井与重型采掘枢纽', ocean: '裂谷深井矿、热泉硫碳井与深海采掘枢纽' }
      }
    },
    {
      id: 'farm',
      overviewPos: [96, 164],
      hotspotR: 32,
      unlockTech: 'farming',
      eraNames: {
        1: { land: '农田沃土', ocean: '潮汐礁坪' },
        2: { land: '灌溉良田', ocean: '潮汐藻庄' },
        3: { land: '水车庄园', ocean: '潮汐藻园' }
      },
      eraHints: {
        1: { land: '开垦农田、架空粮仓、畜栏与灌溉水渠', ocean: '潮汐藻贝田、冷流储鲜窖、养殖栏与导流渠' },
        2: { land: '灌溉庄园、砖砌大粮仓与石砌高架水渠', ocean: '梯级藻贝田、承压保鲜仓与承压暖流干渠' },
        3: { land: '铁犁大庄园、钢箍粮库与水车磨坊动力站', ocean: '深海轮作藻场、钢骨保鲜仓与潮汐轮机动力站' }
      }
    },
    {
      id: 'academy',
      overviewPos: [208, 42],
      hotspotR: 30,
      unlockTech: 'imperial_academy',
      eraNames: {
        1: { land: '高地星丘', ocean: '静谧海山' },
        2: { land: '高地星丘', ocean: '静谧海山' },
        3: { land: '帝国学院', ocean: '深海博物院' }
      },
      eraHints: {
        1: { land: '尚未开辟的高地，待铁器时代立起帝国学院', ocean: '尚未开辟的深海孤山，待铁器时代立起博物总院' },
        2: { land: '尚未开辟的高地，待铁器时代立起帝国学院', ocean: '尚未开辟的深海孤山，待铁器时代立起博物总院' },
        3: { land: '帝国学院、光学观星台与活字印书坊科研中枢', ocean: '深海博物总院、晶镜观潮台与声纹铭印厅中枢' }
      }
    }
  ];

  const TECH_UNLOCKS_ZONE = {
    club: 'river',
    bone_tools: 'quarry',
    farming: 'farm',
    imperial_academy: 'academy'
  };

  // =========================================================================
  // 3. 10 项渐进基础资源 + 7 项原地演进手工/工业成品（绝不清零）
  // =========================================================================
  const BASE_RESOURCES = [
    {
      id: 'food', era: 1, defaultName: '粮食', oceanName: '藻贝粮产',
      desc: '农田、庄园与渔猎收成，维系全文明人口生存与稳步繁衍。',
      oceanDesc: '潮汐藻贝田与深海捕捞收成，维系全海国人口生存与稳步繁衍。',
      color: '#15803d', barCls: 'bg-emerald-600', textCls: 'text-emerald-800',
      baseCap: 160, initialUnlocked: true, tradeable: true,
      marketBuy: 1.60, marketSell: 0.40, routeVol: 2.8
    },
    {
      id: 'lumber', era: 1, defaultName: '木材', oceanName: '巨藻韧木',
      desc: '营地与锯木厂供给的基础建材及燃料，贯穿三个时代的城建与冶炼。',
      oceanDesc: '高密硬化深海巨藻茎柱，贯穿三个时代的深海营建与热泉导流配材。',
      color: '#92400e', barCls: 'bg-amber-700', textCls: 'text-amber-900',
      baseCap: 130, initialUnlocked: true, tradeable: true,
      marketBuy: 1.80, marketSell: 0.45, routeVol: 2.4
    },
    {
      id: 'stone', era: 1, defaultName: '石料', oceanName: '玄武礁石',
      desc: '采石场开采的坚硬岩块，用于建筑地基、砖石水泥与宏伟奇观。',
      oceanDesc: '深海玄武岩壁开采的厚重礁石，用于建筑基盘、玄武砖水泥与宏伟奇观。',
      color: '#57534e', barCls: 'bg-stone-600', textCls: 'text-stone-700',
      baseCap: 110, initialUnlocked: false, unlockTech: 'bone_tools', tradeable: true,
      marketBuy: 2.10, marketSell: 0.52, routeVol: 2.0
    },
    {
      id: 'furs', era: 1, defaultName: '毛皮', oceanName: '海兽韧皮',
      desc: '渔猎营棚与驯化畜栏产出的柔韧兽皮，用于纺织绳网、帆布与礼仪。',
      oceanDesc: '深海捕捞与海兽养殖产出的致密韧皮，用于编织藻网、藻锦与深海装具。',
      color: '#b45309', barCls: 'bg-orange-600', textCls: 'text-orange-800',
      baseCap: 85, initialUnlocked: false, unlockTech: 'cordage', tradeable: true,
      marketBuy: 2.40, marketSell: 0.60, routeVol: 1.7
    },
    {
      id: 'knowledge', era: 1, defaultName: '知识', oceanName: '潮汐铭典',
      desc: '从日晷历法演进至泥板典籍与学院科学，驱动 88 项连贯科技突破。',
      oceanDesc: '从潮汐石标演进至玄武铭典与深海博物学，驱动 88 项连贯科技突破。',
      color: '#0f766e', barCls: 'bg-teal-600', textCls: 'text-teal-800',
      baseCap: 80, initialUnlocked: false, unlockTech: 'sundial', tradeable: false
    },
    {
      id: 'copper', era: 1, defaultName: '铜矿', oceanName: '热泉铜矿',
      desc: '红铜与青铜冶金之源，由金属矿井与矿工开采，可跨时代持续积累。',
      oceanDesc: '海底热泉析出的富铜矿脉，深海红铜与青铜冶金之源。',
      color: '#0e7490', barCls: 'bg-cyan-700', textCls: 'text-cyan-800',
      baseCap: 75, initialUnlocked: false, unlockTech: 'prospecting', tradeable: true,
      marketBuy: 3.40, marketSell: 0.85, routeVol: 1.35
    },
    {
      id: 'tin', era: 2, defaultName: '锡矿', oceanName: '海岭锡砂',
      desc: '青铜时代寻得的关键合金伴矿，与铜矿熔铸青铜锭。',
      oceanDesc: '海底海岭沉积的稀有锡砂，与热泉铜矿压铸深海青铜锭。',
      color: '#475569', barCls: 'bg-slate-500', textCls: 'text-slate-700',
      baseCap: 95, initialUnlocked: false, unlockTech: 'tin_prospecting', tradeable: true,
      marketBuy: 4.20, marketSell: 1.05, routeVol: 1.05
    },
    {
      id: 'gold', era: 2, defaultName: '金币国库', oceanName: '珠贝国库',
      desc: '城邦与帝国通用货币，源自税收、司库财官与出口商路，用于贸易、募军与并购。',
      oceanDesc: '礁邦与海国通用珠贝合金币，源自税收、铭币财官与洋流商路。',
      color: '#b45309', barCls: 'bg-amber-500', textCls: 'text-amber-800',
      baseCap: 280, initialUnlocked: false, unlockTech: 'coinage', tradeable: false
    },
    {
      id: 'iron_ore', era: 3, defaultName: '铁矿', oceanName: '裂谷铁砂',
      desc: '铁器时代主矿，产自深井金属矿，可由双轴鼓风高炉「增产模式」稳定增幅。',
      oceanDesc: '深海黑烟囱裂谷沉积的富铁矿砂，可由双轴热泉高炉稳定增幅。',
      color: '#334155', barCls: 'bg-slate-700', textCls: 'text-slate-800',
      baseCap: 160, initialUnlocked: false, unlockTech: 'bloomery_iron', tradeable: true,
      marketBuy: 3.20, marketSell: 0.80, routeVol: 1.6
    },
    {
      id: 'coal', era: 3, defaultName: '煤炭', oceanName: '热泉硫碳',
      desc: '高热值能源与炼钢还原剂，驱动双轴高炉炼钢、光学玻璃与蒸汽锅炉。',
      oceanDesc: '深海热泉裂隙沉积的高能硫碳矿团，驱动热泉高炉炼钢、晶镜与超压涡轮。',
      color: '#1e293b', barCls: 'bg-zinc-700', textCls: 'text-zinc-800',
      baseCap: 140, initialUnlocked: false, unlockTech: 'coal_prospecting', tradeable: true,
      marketBuy: 3.80, marketSell: 0.95, routeVol: 1.4
    }
  ];

  // 7 项手工与工业成品（无上限；tools/fabric/masonry 随时代与科技原地演化名称与图标）
  const CRAFT_RESOURCES = [
    {
      id: 'tools', era: 1, textCls: 'text-amber-900',
      unlockTech: 'workshop_tech', workerJob: 'artisan',
      recipe: { lumber: 18, stone: 22 },
      eraNames: {
        1: { land: '石器骨具', ocean: '骨礁工具', icon: '🪓' },
        2: { land: '青铜农具件', ocean: '青铜礁具', icon: '⛏' },
        3: { land: '精铁工具', ocean: '精钢礁具', icon: '🔧' }
      },
      upgradeTechs: { 2: 'bronze_plough', 3: 'bloomery_iron' },
      desc: '贯穿文明演进的通用器具，随时代由骨石工具升级为青铜农具件与精铁工具。',
      oceanDesc: '贯穿深海文明的通用器具，随时代由骨礁工具升级为青铜礁具与精钢礁具。'
    },
    {
      id: 'fabric', era: 1, textCls: 'text-orange-900',
      unlockTech: 'cordage', workerJob: 'artisan',
      recipe: { lumber: 14, furs: 14 },
      eraNames: {
        1: { land: '绳网织物', ocean: '海藻绳网', icon: '🪢' },
        2: { land: '精纺织物', ocean: '发光藻锦', icon: '🧵' },
        3: { land: '工业帆布', ocean: '钢丝藻网', icon: '⛵' }
      },
      upgradeTechs: { 2: 'loom_weaving', 3: 'grand_harbor_tech' },
      desc: '由纤维与韧皮编织而成，随时代从绳网升级为精纺织物与高强工业帆布。',
      oceanDesc: '由巨藻细丝与海兽韧皮编织而成，随时代升级为发光藻锦与耐压钢丝藻网。'
    },
    {
      id: 'masonry', era: 1, textCls: 'text-rose-900',
      unlockTech: 'pottery', workerJob: 'artisan',
      recipe: { stone: 28, lumber: 10 },
      eraNames: {
        1: { land: '陶砖石坯', ocean: '礁泥石坯', icon: '🧱' },
        2: { land: '烧制砖石', ocean: '凝结玄武砖', icon: '🏛' },
        3: { land: '灰浆水泥', ocean: '火山灰水泥', icon: '🏗' }
      },
      upgradeTechs: { 2: 'brick_firing', 3: 'pozzolan_cement' },
      desc: '核心建筑砌材，随时代从陶砖石坯升级为烧制砖石，最终进化为灰浆水泥。',
      oceanDesc: '深海核心砌材，随时代从礁泥石坯升级为凝结玄武砖，最终进化为水下火山灰水泥。'
    },
    {
      id: 'bronze', era: 2, textCls: 'text-amber-800',
      unlockTech: 'bronze_smelting', workerJob: 'smelter',
      recipe: { copper: 10, tin: 6, lumber: 4 },
      eraNames: {
        1: { land: '青铜锭', ocean: '深海青铜锭', icon: '🥉' },
        2: { land: '青铜锭', ocean: '深海青铜锭', icon: '🥉' },
        3: { land: '青铜锭', ocean: '深海青铜锭', icon: '🥉' }
      },
      desc: '铜锡按比例熔合而成的坚韧合金锭，支撑青铜城邦建筑、商船与太阳阶梯塔。',
      oceanDesc: '热泉铜矿与海岭锡砂压铸出的耐蚀合金锭，支撑深海礁邦建筑与潮汐神殿。'
    },
    {
      id: 'iron', era: 3, textCls: 'text-slate-900',
      unlockTech: 'bloomery_iron', workerJob: 'smelter',
      recipe: { iron_ore: 14, lumber: 4 },
      eraNames: {
        1: { land: '熟铁锭', ocean: '淬海熟铁', icon: '⚙' },
        2: { land: '熟铁锭', ocean: '淬海熟铁', icon: '⚙' },
        3: { land: '熟铁锭', ocean: '淬海熟铁', icon: '⚙' }
      },
      desc: '铁矿块炼而成的坚韧熟铁锭，铁器时代机械传动、要塞与精钢之母材。',
      oceanDesc: '裂谷铁砂经热泉淬炼而成的耐蚀熟铁，深海机械与钢堡之母材。'
    },
    {
      id: 'steel', era: 3, textCls: 'text-indigo-950',
      unlockTech: 'steel_carburizing', workerJob: 'smelter',
      recipe: { iron_ore: 16, coal: 6, iron: 2 },
      eraNames: {
        1: { land: '精钢锭', ocean: '深海合金钢', icon: '🔩' },
        2: { land: '精钢锭', ocean: '深海合金钢', icon: '🔩' },
        3: { land: '精钢锭', ocean: '深海合金钢', icon: '🔩' }
      },
      desc: '主要由双轴鼓风高炉「精钢冶炼模式」严格按料持续炼出（亦可紧急手工渗碳）。',
      oceanDesc: '主要由双轴热泉高炉「合金钢模式」严格按料持续炼出（亦可紧急手工压渗）。'
    },
    {
      id: 'glass', era: 3, textCls: 'text-cyan-900',
      unlockTech: 'glass_blowing', workerJob: 'artisan',
      recipe: { stone: 20, coal: 4 },
      eraNames: {
        1: { land: '光学玻璃', ocean: '热泉晶镜', icon: '🔬' },
        2: { land: '光学玻璃', ocean: '热泉晶镜', icon: '🔬' },
        3: { land: '光学玻璃', ocean: '热泉晶镜', icon: '🔬' }
      },
      desc: '以石英石砂与高热熔制的透光精镜，用于观星天文台与旋转钢铁灯塔。',
      oceanDesc: '以高纯矽砂与热泉高温熔铸的耐压晶镜，用于晶镜观潮台与观测穹顶。'
    }
  ];

  // =========================================================================
  // 4. 10 项连贯人口岗位（永不重置，随时代平滑解锁）
  // =========================================================================
  const JOBS = [
    {
      id: 'farmer', uncapped: true, unlockTech: null,
      defaultName: '农夫', oceanName: '藻农',
      desc: '采集并耕作食源供养全族（新人口默认 ★ 补位岗位）。',
      oceanDesc: '照料潮汐藻贝田培育巨藻与贝肉（新人口默认 ★ 补位岗位）。'
    },
    {
      id: 'lumberjack', uncapped: true, unlockTech: 'stone_axe',
      defaultName: '林木工', oceanName: '巨藻采工',
      desc: '采伐建材供给建房、器作与冶炼燃料。',
      oceanDesc: '收割高密巨藻韧木供给深海营建与热泉配材。'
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
      desc: '开采铜矿；解锁寻锡探脉后同步采锡；步入铁器后同步采掘铁矿。',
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
      desc: '在铸坊与高炉熔铸青铜锭、熟铁锭，并强化双轴高炉炼钢效率与省料。',
      oceanDesc: '在铸室与热泉高炉压铸深海青铜、淬海熟铁，并强化合金钢效率与省耗。'
    },
    {
      id: 'artisan', uncapped: false, unlockTech: 'workshop_tech',
      defaultName: '百工匠师', oceanName: '深海工匠',
      desc: '在工坊、织坊与玻璃工坊消耗原料自动制造工具、织物、砖石水泥与光学玻璃。',
      oceanDesc: '在礁坊、藻锦坊与晶镜室消耗原料自动制造礁具、藻网、玄武砖水泥与热泉晶镜。'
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
      desc: '在火塘、书库、学院与观星台持续钻研历法、典籍与格物科学。',
      oceanDesc: '在议事礁、铭典馆、博物院与观潮台持续钻研潮汐铭典与深海博物学。'
    },
    {
      id: 'soldier', uncapped: false, unlockTech: 'watchtower_tech',
      defaultName: '常备卫兵', oceanName: '礁甲卫士',
      eraNames: {
        1: { land: '部落守卫', ocean: '珊瑚守卫' },
        2: { land: '青铜甲兵', ocean: '礁甲卫士' },
        3: { land: '铁甲军团', ocean: '钢甲卫团' }
      },
      desc: '巡防击退袭扰、执行探路，并在青铜/铁器时代经略邻邦与整合行省（每名扣 0.42% 士气）。',
      oceanDesc: '守卫礁城击退海兽袭扰、执行海沟探路，并在后期经略邻邦与整合海省（每名扣 0.42% 士气）。'
    }
  ];

  // =========================================================================
  // 5. 7 大 Evolve 风格建筑分类 + 27 座统一连贯建筑（10 核心原地升级 + 17 扩展）
  // =========================================================================
  const BUILDING_CATEGORIES = [
    { id: 'housing',  name: '居住与人口',     oceanName: '礁居与族群', icon: '🏠', accentCls: 'bld-cat-housing' },
    { id: 'food',     name: '农粮与供给',     oceanName: '藻粮与捕捞', icon: '🌾', accentCls: 'bld-cat-food' },
    { id: 'storage',  name: '仓储与后勤',     oceanName: '礁窖与仓储', icon: '📦', accentCls: 'bld-cat-storage' },
    { id: 'resource', name: '资源采掘',       oceanName: '礁矿与采割', icon: '⛏', accentCls: 'bld-cat-resource' },
    { id: 'industry', name: '工坊与动力',     oceanName: '工室与动力', icon: '⚙', accentCls: 'bld-cat-industry' },
    { id: 'science',  name: '科研与文教',     oceanName: '铭典与礼乐', icon: '📚', accentCls: 'bld-cat-science' },
    { id: 'civic',    name: '商贸市政与军防', oceanName: '商盟与海防', icon: '🏛', accentCls: 'bld-cat-civic' }
  ];

  const BUILDINGS = [
    // ---------- A. 10 座原地换代升级核心建筑 ----------
    {
      id: 'housing', category: 'housing', core: true, isHousing: true, era: 1, zone: 'center',
      unlockTech: 'shelter', baseCost: { lumber: 24, stone: 12 }, costScale: 1.24,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '简易窝棚', oceanName: '浅礁居穴',
          sprite: 'bld_hut', oceanSprite: 'bld_ocean_hut',
          desc: '遮风挡雨的部落居所，每座提供 +2 人口上限（营地火塘自带 1 基础容量；后续随科技原地升级为夯砖民居与石砌民宅）。',
          oceanDesc: '遮挡暗流的浅礁居室，每座提供 +2 人口上限（浅礁营心自带 1 基础容量；后续随科技原地升级为珊瑚民居与玄武礁居）。',
          shortFx: '+2 人口上限', oceanShortFx: '+2 人口上限',
          stats: { popCap: 2 }
        },
        {
          era: 2, upgradeTech: 'brick_housing',
          landName: '夯砖民居', oceanName: '珊瑚民居',
          sprite: 'bld_b_house', oceanSprite: 'bld_b_ocean_house',
          desc: '原地换代为规整砖石民宅，保留全部既有数量，每座跃升至 +3 人口上限！',
          oceanDesc: '原地换代为珊瑚石加固民居，保留全部既有数量，每座跃升至 +3 人口上限！',
          shortFx: '+3 人口上限 (T2)', oceanShortFx: '+3 人口上限 (T2)',
          stats: { popCap: 3 }
        },
        {
          era: 3, upgradeTech: 'stone_townhouse_tech',
          landName: '石砌民宅', oceanName: '玄武礁居',
          sprite: 'bld_i_house', oceanSprite: 'bld_i_ocean_house',
          desc: '原地换代为坚固连栋石砌民宅，保留全部既有数量，每座跃升至 +4 人口上限！',
          oceanDesc: '原地换代为玄武岩拱耐压礁居，保留全部既有数量，每座跃升至 +4 人口上限！',
          shortFx: '+4 人口上限 (T3)', oceanShortFx: '+4 人口上限 (T3)',
          stats: { popCap: 4 }
        }
      ]
    },
    {
      id: 'mansion', category: 'housing', core: true, isHousing: true, era: 1, zone: 'center',
      unlockTech: 'longhouse_tech', baseCost: { lumber: 125, stone: 115, tools: 5, fabric: 5 }, costScale: 1.29,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '木石长屋', oceanName: '珊瑚大穴',
          sprite: 'bld_longhouse', oceanSprite: 'bld_ocean_longhouse',
          desc: '宽敞的多室合居长屋，每座 +5 人口上限、+2% 士气，缓解高人口拥挤。',
          oceanDesc: '多室连通的宽阔珊瑚大穴，每座 +5 人口上限、+2% 士气，缓解拥挤。',
          shortFx: '+5 人口 · 士气 +2%', oceanShortFx: '+5 人口 · 士气 +2%',
          stats: { popCap: 5, morale: 2 }
        },
        {
          era: 2, upgradeTech: 'courtyard_villa_tech',
          landName: '柱廊庭院', oceanName: '拱顶礁宅',
          sprite: 'bld_b_villa', oceanSprite: 'bld_b_ocean_villa',
          desc: '原地升级为砖石柱廊宅院，每座跃升至 +7 人口上限、+2.5% 士气。',
          oceanDesc: '原地升级为玄武拱顶暖流礁宅，每座跃升至 +7 人口上限、+2.5% 士气。',
          shortFx: '+7 人口 · 士气 +2.5% (T2)', oceanShortFx: '+7 人口 · 士气 +2.5% (T2)',
          stats: { popCap: 7, morale: 2.5 }
        },
        {
          era: 3, upgradeTech: 'iron_rebar',
          landName: '帝国公寓楼', oceanName: '多层钢骨礁厦',
          sprite: 'bld_i_insula', oceanSprite: 'bld_i_ocean_insula',
          desc: '原地升级为钢筋水泥多层大都会公寓，每座跃升至 +10 人口上限、+3% 士气！',
          oceanDesc: '原地升级为钢骨火山灰水泥多层礁厦，每座跃升至 +10 人口上限、+3% 士气！',
          shortFx: '+10 人口 · 士气 +3% (T3)', oceanShortFx: '+10 人口 · 士气 +3% (T3)',
          stats: { popCap: 10, morale: 3 }
        }
      ]
    },
    {
      id: 'farm', category: 'food', core: true, era: 1, zone: 'farm',
      unlockTech: 'farming', baseCost: { lumber: 24, food: 20 }, costScale: 1.28,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '开垦农田', oceanName: '潮汐藻贝田',
          sprite: 'bld_pasture', oceanSprite: 'bld_ocean_pen',
          desc: '平整肥沃土地，每块提升农夫产出 +12% 并提供 +0.15/s 基础收成。',
          oceanDesc: '平整光照礁坪培育巨藻贝群，每块提升藻农产出 +12% 并提供 +0.15/s 基础收成。',
          shortFx: '农产 +12% · +0.15 粮/s', oceanShortFx: '藻产 +12% · +0.15 粮/s',
          stats: { farmBonus: 0.12, passiveFood: 0.15 }
        },
        {
          era: 2, upgradeTech: 'bronze_plough',
          landName: '灌溉庄园', oceanName: '梯级藻贝田',
          sprite: 'bld_pasture', oceanSprite: 'bld_ocean_pen',
          desc: '配齐青铜深犁与沟渠，原地升级为灌溉庄园，每座 +16% 农产、+0.28 粮/s。',
          oceanDesc: '配齐铜刃耕耙与梯级流槽，原地升级为梯级藻贝田，每座 +16% 藻产、+0.28 粮/s。',
          shortFx: '农产 +16% · +0.28 粮/s (T2)', oceanShortFx: '藻产 +16% · +0.28 粮/s (T2)',
          stats: { farmBonus: 0.16, passiveFood: 0.28 }
        },
        {
          era: 3, upgradeTech: 'iron_plough',
          landName: '铁犁大庄园', oceanName: '深海轮作藻场',
          sprite: 'bld_pasture', oceanSprite: 'bld_ocean_pen',
          desc: '原地升级为重型铁犁轮作大庄园，每座跃升至 +20% 农产、+0.45 粮/s！',
          oceanDesc: '原地升级为深海轮作大藻场，每座跃升至 +20% 藻产、+0.45 粮/s！',
          shortFx: '农产 +20% · +0.45 粮/s (T3)', oceanShortFx: '藻产 +20% · +0.45 粮/s (T3)',
          stats: { farmBonus: 0.20, passiveFood: 0.45 }
        }
      ]
    },
    {
      id: 'granary', category: 'storage', core: true, isStorage: true, era: 1, zone: 'farm',
      unlockTech: 'storage', baseCost: { lumber: 44, stone: 30 }, costScale: 1.28,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '架空粮仓', oceanName: '冷流储鲜窖',
          sprite: 'bld_granary', oceanSprite: 'bld_ocean_granary',
          desc: '干爽防潮的储粮仓，每座 +250 粮食上限、+40 基础仓容，首座令食物腐败减半。',
          oceanDesc: '引冷流保鲜的深海鲜窖，每座 +250 藻贝上限、+40 基础仓容，首座令损耗减半。',
          shortFx: '粮限 +250 · 抗腐败', oceanShortFx: '藻贝限 +250 · 保鲜',
          stats: { foodCap: 250, baseResCap: 40 }
        },
        {
          era: 2, upgradeTech: 'brick_firing',
          landName: '砖砌大粮仓', oceanName: '承压保鲜仓',
          sprite: 'bld_b_granary', oceanSprite: 'bld_b_ocean_granary',
          desc: '原地升级为通风砖砌大粮仓，每座跃升至 +480 粮限与 +100 建材上限！',
          oceanDesc: '原地升级为承压玄武穹顶保鲜仓，每座跃升至 +480 藻贝限与 +100 礁材上限！',
          shortFx: '粮限 +480 · 建材 +100 (T2)', oceanShortFx: '藻限 +480 · 礁材 +100 (T2)',
          stats: { foodCap: 480, baseResCap: 100 }
        },
        {
          era: 3, upgradeTech: 'iron_silos',
          landName: '钢箍粮库', oceanName: '钢骨保鲜仓',
          sprite: 'bld_i_silo', oceanSprite: 'bld_i_ocean_silo',
          desc: '原地升级为钢箍密封大粮库，每座跃升至 +880 粮限、+200 建材上限并再降腐败！',
          oceanDesc: '原地升级为钢骨密封冷流仓，每座跃升至 +880 藻贝限、+200 礁材上限并再降损耗！',
          shortFx: '粮限 +880 · 建材 +200 (T3)', oceanShortFx: '藻限 +880 · 礁材 +200 (T3)',
          stats: { foodCap: 880, baseResCap: 200 }
        }
      ]
    },
    {
      id: 'shed', category: 'storage', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'storage', baseCost: { lumber: 48, stone: 36 }, costScale: 1.28,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '储物棚', oceanName: '珊瑚储洞',
          sprite: 'bld_shed', oceanSprite: 'bld_ocean_granary',
          desc: '防潮避雨的公用仓棚，每座大幅扩充建材、石料、毛皮与各类矿石上限。',
          oceanDesc: '防蚀避流的珊瑚储洞，每座大幅扩充巨藻韧木、玄武礁石、韧皮与矿脉上限。',
          shortFx: '木/石 +115 · 皮/矿 +65', oceanShortFx: '藻木/礁石 +115 · 皮/矿 +65',
          stats: { matCap: 115, fursCap: 65, oreCap: 60 }
        },
        {
          era: 2, upgradeTech: 'standard_weights',
          landName: '砖石货栈', oceanName: '玄武货栈',
          sprite: 'bld_b_kiln', oceanSprite: 'bld_b_ocean_granary',
          desc: '原地升级为标准化砖石大货栈，每座跃升至 +240 建材与 +150 矿石上限！',
          oceanDesc: '原地升级为标准化玄武大货栈，每座跃升至 +240 礁材与 +150 矿砂上限！',
          shortFx: '木/石 +240 · 矿 +150 (T2)', oceanShortFx: '藻/礁 +240 · 矿 +150 (T2)',
          stats: { matCap: 240, fursCap: 120, oreCap: 150 }
        },
        {
          era: 3, upgradeTech: 'pozzolan_cement',
          landName: '帝国大仓库', oceanName: '深海钢骨仓',
          sprite: 'bld_i_cement', oceanSprite: 'bld_i_ocean_silo',
          desc: '原地升级为水泥钢筋帝国大仓库，每座跃升至 +500 建材与 +380 铁煤矿石上限！',
          oceanDesc: '原地升级为火山灰水泥深海钢骨仓，每座跃升至 +500 礁材与 +380 铁碳上限！',
          shortFx: '木/石 +500 · 矿煤 +380 (T3)', oceanShortFx: '藻/礁 +500 · 铁碳 +380 (T3)',
          stats: { matCap: 500, fursCap: 220, oreCap: 380 }
        }
      ]
    },
    {
      id: 'workshop', category: 'industry', core: true, era: 1, zone: 'industry',
      unlockTech: 'workshop_tech', baseCost: { lumber: 58, stone: 52, tools: 2 }, costScale: 1.30,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '石器工坊', oceanName: '礁石工坊',
          sprite: 'bld_workshop', oceanSprite: 'bld_ocean_workshop',
          desc: '集中打制器物的作坊，每座 +1 工匠岗位、自动加工速度 +10%。',
          oceanDesc: '集中打磨礁具与压坯的工室，每座 +1 工匠岗位、自动加工速度 +10%。',
          shortFx: '+1 工匠 · 加工速 +10%', oceanShortFx: '+1 工匠 · 加工速 +10%',
          stats: { artisanSlots: 1, craftSpeed: 0.10, craftYield: 0 }
        },
        {
          era: 2, upgradeTech: 'brick_firing',
          landName: '砖纺大工坊', oceanName: '热泉压砖工室',
          sprite: 'bld_b_kiln', oceanSprite: 'bld_b_ocean_foundry',
          desc: '原地升级为砖纺综合大工坊，每座 +2 工匠岗位、加工速度 +14%、砖石转化 +3%。',
          oceanDesc: '原地升级为热泉压砖综合工室，每座 +2 工匠岗位、加工速度 +14%、玄武砖 +3%。',
          shortFx: '+2 工匠 · 速 +14% (T2)', oceanShortFx: '+2 工匠 · 速 +14% (T2)',
          stats: { artisanSlots: 2, craftSpeed: 0.14, craftYield: 0.02 }
        },
        {
          era: 3, upgradeTech: 'precision_machinery',
          landName: '精密机械工坊', oceanName: '深海精密工室',
          sprite: 'bld_i_cement', oceanSprite: 'bld_i_ocean_turbine',
          desc: '原地升级为精密齿轮驱动大工坊，每座 +2 工匠、加工速度 +20%、成品转化 +3.5%！',
          oceanDesc: '原地升级为深海精密涡轮工室，每座 +2 工匠、加工速度 +20%、成品转化 +3.5%！',
          shortFx: '+2 工匠 · 速 +20% · 效 +3.5% (T3)', oceanShortFx: '+2 工匠 · 速 +20% · 效 +3.5% (T3)',
          stats: { artisanSlots: 2, craftSpeed: 0.20, craftYield: 0.035 }
        }
      ]
    },
    {
      id: 'market', category: 'civic', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'barter_post', baseCost: { lumber: 130, stone: 115, masonry: 5, fabric: 6 }, costScale: 1.34,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '易物市集', oceanName: '浅礁易货台',
          sprite: 'bld_market', oceanSprite: 'bld_ocean_workshop',
          desc: '氏族互通有无的交换场地，解锁「以物易物」并每座 +1.5% 全局产出（最高 +6%）。',
          oceanDesc: '礁群互通有无的交易礁台，解锁「以物易物」并每座 +1.5% 全局产出（最高 +6%）。',
          shortFx: '解锁以物易物 · 全局 +1.5%', oceanShortFx: '解锁以物易物 · 全局 +1.5%',
          stats: { globalBonus: 0.015, bankerSlots: 0, goldCap: 0 }
        },
        {
          era: 2, upgradeTech: 'agora_market',
          landName: '城邦集市', oceanName: '暖流易货广场',
          sprite: 'bld_b_market', oceanSprite: 'bld_b_ocean_market',
          desc: '原地升级为城邦集市，开启 4:1 金币买卖！每座 +1 财官、+280 金库上限、全局 +2%。',
          oceanDesc: '原地升级为暖流易货广场，开启 4:1 珠贝买卖！每座 +1 财官、+280 国库上限、全局 +2%。',
          shortFx: '4:1 金币买卖 · +1 财官 · 金限 +280 (T2)', oceanShortFx: '4:1 珠贝买卖 · +1 财官 · 库限 +280 (T2)',
          stats: { globalBonus: 0.02, bankerSlots: 1, goldCap: 280 }
        },
        {
          era: 3, upgradeTech: 'imperial_exchange',
          landName: '帝国交易所', oceanName: '深海总商所',
          sprite: 'bld_b_market', oceanSprite: 'bld_b_ocean_market',
          desc: '原地升级为帝国交易所，每座 +2 财官、+720 国库上限、商贸卖出加成 +4%！',
          oceanDesc: '原地升级为深海总商所，每座 +2 财官、+720 国库上限、洋流卖出加成 +4%！',
          shortFx: '+2 财官 · 金限 +720 · 卖出 +4% (T3)', oceanShortFx: '+2 财官 · 库限 +720 · 卖出 +4% (T3)',
          stats: { globalBonus: 0.025, bankerSlots: 2, goldCap: 720 }
        }
      ]
    },
    {
      id: 'metal_mine', category: 'resource', core: true, isStorage: true, era: 1, zone: 'quarry',
      unlockTech: 'prospecting', baseCost: { lumber: 120, stone: 145, tools: 6, fabric: 5 }, costScale: 1.35,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '露天铜矿', oceanName: '热泉铜矿口',
          sprite: 'bld_mine_portal', oceanSprite: 'bld_ocean_mine',
          desc: '顺着孔雀石矿脉开掘，每座 +0.65 铜矿/s、矿工效率 +10%、+65 矿石上限。',
          oceanDesc: '沿热泉富铜烟囱采掘，每座 +0.65 热泉铜/s、矿员效率 +10%、+65 矿砂上限。',
          shortFx: '+0.65 铜/s · 矿产 +10% · 矿限 +65', oceanShortFx: '+0.65 铜/s · 采矿 +10% · 矿限 +65',
          stats: { oreCap: 65, minerBonus: 0.10, passiveCopper: 0.65, passiveTin: 0, passiveIron: 0 }
        },
        {
          era: 2, upgradeTech: 'tin_prospecting',
          landName: '铜锡双矿井', oceanName: '海岭铜锡矿',
          sprite: 'bld_b_mine', oceanSprite: 'bld_b_ocean_foundry',
          desc: '原地升级为铜锡双矿井，每座 +0.85 铜/s、+0.55 锡/s、矿产 +14%、矿石上限 +150！',
          oceanDesc: '原地升级为海岭铜锡矿口，每座 +0.85 铜/s、+0.55 锡砂/s、采矿 +14%、矿限 +150！',
          shortFx: '+0.85铜/+0.55锡/s · 矿限 +150 (T2)', oceanShortFx: '+0.85铜/+0.55锡/s · 矿限 +150 (T2)',
          stats: { oreCap: 150, minerBonus: 0.14, passiveCopper: 0.85, passiveTin: 0.55, passiveIron: 0 }
        },
        {
          era: 3, upgradeTech: 'deep_iron_mining',
          landName: '深井金属矿', oceanName: '裂谷深井矿',
          sprite: 'bld_i_iron_mine', oceanSprite: 'bld_i_ocean_furnace',
          desc: '原地升级为深井综合金属矿，每座 +1.0 铜/+0.75 锡/+1.2 铁矿/s，矿石上限 +340！',
          oceanDesc: '原地升级为裂谷深井综合矿，每座 +1.0 铜/+0.75 锡/+1.2 铁砂/s，矿限 +340！',
          shortFx: '+1.2铁/+1.0铜/+0.75锡/s · 矿限 +340 (T3)', oceanShortFx: '+1.2铁/+1.0铜/+0.75锡/s · 矿限 +340 (T3)',
          stats: { oreCap: 340, minerBonus: 0.18, passiveCopper: 1.0, passiveTin: 0.75, passiveIron: 1.2 }
        }
      ]
    },
    {
      id: 'smelter', category: 'industry', core: true, era: 1, zone: 'industry', fireRelated: true,
      unlockTech: 'high_kiln', baseCost: { stone: 280, masonry: 16, copper: 140, tools: 12 }, costScale: 1.38,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '高温陶窑', oceanName: '热泉高温腔',
          sprite: 'bld_kiln', oceanSprite: 'bld_ocean_smelter',
          desc: '鼓风提温的耐火大窑，每座提升铜矿 +14%、陶砖 +5%，是晋升青铜时代的必备设施！',
          oceanDesc: '引聚热泉高压的高温熔腔，每座提升热泉铜 +14%、石坯 +5%，晋升青铜时代必备！',
          shortFx: '铜产 +14% · 砌材 +5% · 晋升青铜必备', oceanShortFx: '铜产 +14% · 砌材 +5% · 晋升青铜必备',
          stats: { smelterSlots: 1, copperBonus: 0.14, masonryYield: 0.05 }
        },
        {
          era: 2, upgradeTech: 'bronze_smelting',
          landName: '青铜铸坊', oceanName: '深海青铜铸室',
          sprite: 'bld_b_foundry', oceanSprite: 'bld_b_ocean_foundry',
          desc: '原地升级为青铜铸坊，每座提供 +2 冶铸炉工岗位，持续熔铸青铜锭，并提速 +12%！',
          oceanDesc: '原地升级为深海青铜铸室，每座提供 +2 热泉炉师岗位，持续压铸深海青铜，提速 +12%！',
          shortFx: '+2 炉工 · 铸铜速 +12% (T2)', oceanShortFx: '+2 炉师 · 铸铜速 +12% (T2)',
          stats: { smelterSlots: 2, copperBonus: 0.18, smeltSpeed: 0.12 }
        },
        {
          era: 3, upgradeTech: 'blast_furnace_tech',
          landName: '双轴鼓风高炉', oceanName: '双轴热泉高炉',
          sprite: 'bld_i_furnace', oceanSprite: 'bld_i_ocean_furnace',
          desc: '原地升级为双轴鼓风高炉！每座提供 1 个独立双轴炉槽（自由配燃料与增铁/炼钢）+ 2 炉工。',
          oceanDesc: '原地升级为双轴热泉高炉！每座提供 1 个独立双轴腔槽（配能源与铁砂/合金钢）+ 2 炉师。',
          shortFx: '+1 双轴高炉槽 · +2 炉工 (T3)', oceanShortFx: '+1 双轴热泉槽 · +2 炉师 (T3)',
          stats: { smelterSlots: 2, copperBonus: 0.22, smeltSpeed: 0.16, furnaceEnabled: true }
        }
      ]
    },
    {
      id: 'library', category: 'science', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'oral_tradition', baseCost: { lumber: 66, stone: 70, fabric: 3 }, costScale: 1.28,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '长老火塘', oceanName: '热泉议事礁',
          sprite: 'bld_sundial', oceanSprite: 'bld_ocean_stele',
          desc: '族人议事与刻石记事之地，每座 +1 学者岗位、+115 知识上限、知识 +5%。',
          oceanDesc: '礁群议事与镌刻潮汐记忆之所，每座 +1 学者岗位、+115 铭典上限、铭典 +5%。',
          shortFx: '+1 学者 · 知识上限 +115', oceanShortFx: '+1 学者 · 铭典上限 +115',
          stats: { scholarSlots: 1, knowCap: 115, knowBonus: 0.05 }
        },
        {
          era: 2, upgradeTech: 'clay_tablets',
          landName: '泥板书库', oceanName: '潮汐铭典馆',
          sprite: 'bld_b_library', oceanSprite: 'bld_b_ocean_library',
          desc: '原地升级为泥板大书库，每座跃升至 +2 学者岗位、+440 知识上限、知识 +9%！',
          oceanDesc: '原地升级为潮汐铭典馆，每座跃升至 +2 学者岗位、+440 铭典上限、铭典 +9%！',
          shortFx: '+2 学者 · 知识上限 +440 (T2)', oceanShortFx: '+2 学者 · 铭典上限 +440 (T2)',
          stats: { scholarSlots: 2, knowCap: 440, knowBonus: 0.09 }
        },
        {
          era: 3, upgradeTech: 'imperial_academy',
          landName: '帝国学院', oceanName: '深海博物总院',
          sprite: 'bld_i_academy', oceanSprite: 'bld_i_ocean_academy',
          desc: '原地升级为帝国学院，每座跃升至 +2 学者、+1550 科学上限，并与印书坊/观星台协同共振！',
          oceanDesc: '原地升级为深海博物总院，每座跃升至 +2 学者、+1550 博物上限，并与铭印厅/观潮台共振！',
          shortFx: '+2 学者 · 科学上限 +1550 (T3)', oceanShortFx: '+2 学者 · 博物上限 +1550 (T3)',
          stats: { scholarSlots: 2, knowCap: 1550, knowBonus: 0.14 }
        }
      ]
    },

    // ---------- B. 17 座连贯扩展建筑（8 石器 + 3 青铜 + 6 铁器） ----------
    {
      id: 'lumber_camp', category: 'resource', core: false, isStorage: true, era: 1, zone: 'industry',
      unlockTech: 'stone_axe', baseCost: { lumber: 32, stone: 18 }, costScale: 1.30,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '伐木营地', oceanName: '巨藻采割棚',
          sprite: 'bld_prop_logs', oceanSprite: 'bld_prop_kelp_rack',
          desc: '集中采伐与堆料，每座提升林木工效率 +10%、建材上限 +60。',
          oceanDesc: '集中采割与捆扎巨藻，每座提升巨藻采工效率 +10%、韧木上限 +60。',
          shortFx: '建材 +10% · 上限 +60', oceanShortFx: '韧木 +10% · 上限 +60',
          stats: { lumberBonus: 0.10, lumberCap: 60 }
        },
        {
          era: 2, upgradeTech: 'bronze_sawmill',
          landName: '大型锯木厂', oceanName: '巨藻成材室',
          sprite: 'bld_workshop', oceanSprite: 'bld_ocean_workshop',
          desc: '装备青铜锯齿升级成材，每座跃升至建材 +15%、建材上限 +160。',
          oceanDesc: '装备青铜割刃升级成材，每座跃升至韧木 +15%、韧木上限 +160。',
          shortFx: '建材 +15% · 上限 +160 (T2)', oceanShortFx: '韧木 +15% · 上限 +160 (T2)',
          stats: { lumberBonus: 0.15, lumberCap: 160 }
        }
      ]
    },
    {
      id: 'quarry_pit', category: 'resource', core: false, isStorage: true, era: 1, zone: 'quarry',
      unlockTech: 'quarrying', baseCost: { lumber: 34, stone: 24 }, costScale: 1.30,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '采石坑', oceanName: '玄武采礁坑',
          sprite: 'bld_prop_stones', oceanSprite: 'bld_prop_stones',
          desc: '沿岩缝开凿优质石块，每座提升石工效率 +10%、石料上限 +60。',
          oceanDesc: '沿玄武岩壁采掘厚重礁石，每座提升采礁工效率 +10%、礁石上限 +60。',
          shortFx: '石料 +10% · 上限 +60', oceanShortFx: '礁石 +10% · 上限 +60',
          stats: { stoneBonus: 0.10, stoneCap: 60 }
        },
        {
          era: 2, upgradeTech: 'masonry_engineering',
          landName: '大型石矿场', oceanName: '深海玄武采场',
          sprite: 'bld_mine_portal', oceanSprite: 'bld_ocean_mine',
          desc: '升级为深层阶梯采石场，每座跃升至石料 +15%、石料上限 +160。',
          oceanDesc: '升级为深海玄武阶梯采场，每座跃升至礁石 +15%、礁石上限 +160。',
          shortFx: '石料 +15% · 上限 +160 (T2)', oceanShortFx: '礁石 +15% · 上限 +160 (T2)',
          stats: { stoneBonus: 0.15, stoneCap: 160 }
        }
      ]
    },
    {
      id: 'hunting_camp', category: 'food', core: false, era: 1, zone: 'river',
      unlockTech: 'cordage', baseCost: { lumber: 52, stone: 26, furs: 8 }, costScale: 1.32,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '渔猎营棚', oceanName: '洋流捕捞站',
          sprite: 'bld_shed', oceanSprite: 'bld_ocean_pen',
          desc: '河岸林边的专业渔猎据点，每座自动产出 +0.45 粮/s 与 +0.48 毛皮/s，+40 毛皮上限。',
          oceanDesc: '洋流通道的专业深海捕捞据点，每座自动产出 +0.45 藻贝/s 与 +0.48 韧皮/s，+40 韧皮上限。',
          shortFx: '+0.45粮/+0.48皮/s · 皮限 +40', oceanShortFx: '+0.45藻/+0.48皮/s · 皮限 +40',
          stats: { passiveFood: 0.45, passiveFurs: 0.48, fursCap: 40 }
        }
      ]
    },
    {
      id: 'pasture', category: 'food', core: false, isStorage: true, era: 1, zone: 'farm',
      unlockTech: 'animal_taming', baseCost: { lumber: 90, food: 75, fabric: 4 }, costScale: 1.34,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '驯化畜栏', oceanName: '深海养殖栏',
          sprite: 'bld_pasture', oceanSprite: 'bld_ocean_pen',
          desc: '围栏圈养草食兽群，每座稳定产出 +0.70 粮/s 与 +0.58 毛皮/s，+120 粮限、+50 皮限。',
          oceanDesc: '围礁圈养温顺海兽与巨贝，每座稳定产出 +0.70 藻贝/s 与 +0.58 韧皮/s，+120 藻限、+50 皮限。',
          shortFx: '+0.70粮/+0.58皮/s · 粮限 +120', oceanShortFx: '+0.70藻/+0.58皮/s · 藻限 +120',
          stats: { passiveFood: 0.70, passiveFurs: 0.58, foodCap: 120, fursCap: 50 }
        }
      ]
    },
    {
      id: 'weaver', category: 'industry', core: false, era: 1, zone: 'industry',
      unlockTech: 'weaving', baseCost: { lumber: 88, furs: 38, fabric: 5 }, costScale: 1.32,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '织布坊', oceanName: '藻网织室',
          sprite: 'bld_b_textile', oceanSprite: 'bld_ocean_workshop',
          desc: '架设织机纺线织网，每座 +1 工匠、织物转化 +4%（最高 +12%）、士气 +1.5%。',
          oceanDesc: '架设深海编网织机，每座 +1 工匠、藻网转化 +4%（最高 +12%）、士气 +1.5%。',
          shortFx: '+1 工匠 · 织物 +4% · 士气 +1.5%', oceanShortFx: '+1 工匠 · 藻网 +4% · 士气 +1.5%',
          stats: { artisanSlots: 1, fabricYield: 0.04, morale: 1.5 }
        },
        {
          era: 2, upgradeTech: 'loom_weaving',
          landName: '精纺染坊', oceanName: '发光藻锦坊',
          sprite: 'bld_b_textile', oceanSprite: 'bld_b_ocean_foundry',
          desc: '升级为多梭精纺染坊，每座 +1 工匠、织物转化 +6%、士气 +2.5%！',
          oceanDesc: '升级为发光藻锦工室，每座 +1 工匠、藻锦转化 +6%、士气 +2.5%！',
          shortFx: '+1 工匠 · 织物 +6% · 士气 +2.5% (T2)', oceanShortFx: '+1 工匠 · 藻锦 +6% · 士气 +2.5% (T2)',
          stats: { artisanSlots: 1, fabricYield: 0.06, morale: 2.5 }
        }
      ]
    },
    {
      id: 'irrigation', category: 'food', core: false, era: 1, zone: 'farm',
      unlockTech: 'irrigation_tech', baseCost: { stone: 85, lumber: 55, tools: 4 }, costScale: 1.34,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '灌溉水渠', oceanName: '洋流导流渠',
          sprite: 'bld_granary', oceanSprite: 'bld_ocean_granary',
          desc: '引水入田稳产增收，每条令全部食源产出 +15% 并减轻旱情损失。',
          oceanDesc: '引导富含养分的暖流流经藻坪，每条令藻贝产出 +15% 并减轻贫营养期损失。',
          shortFx: '食源 +15% · 抗旱', oceanShortFx: '藻贝 +15% · 抗贫营养',
          stats: { foodBonus: 0.15 }
        },
        {
          era: 2, upgradeTech: 'stone_aqueduct',
          landName: '石砌高架水渠', oceanName: '承压暖流干渠',
          sprite: 'bld_b_granary', oceanSprite: 'bld_b_ocean_granary',
          desc: '升级为高架石砌输水渠，每条食源产出跃升至 +22% 且全城士气 +1%！',
          oceanDesc: '升级为玄武承压暖流干渠，每条藻贝产出跃升至 +22% 且全礁士气 +1%！',
          shortFx: '食源 +22% · 士气 +1% (T2)', oceanShortFx: '藻贝 +22% · 士气 +1% (T2)',
          stats: { foodBonus: 0.22, morale: 1 }
        }
      ]
    },
    {
      id: 'culture', category: 'science', core: false, era: 1, zone: 'center',
      unlockTech: 'totem_rite', baseCost: { stone: 130, lumber: 95, masonry: 5, furs: 36 }, costScale: 1.36,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '图腾广场', oceanName: '圣石礁台',
          sprite: 'bld_totem', oceanSprite: 'bld_ocean_stele',
          desc: '树立族群图腾与聚会石台，每座 +5% 士气、+2% 士气上限。',
          oceanDesc: '树立族群铭文圣石与共鸣礁台，每座 +5% 士气、+2% 士气上限。',
          shortFx: '士气 +5% · 上限 +2%', oceanShortFx: '士气 +5% · 上限 +2%',
          stats: { morale: 5, maxMorale: 2 }
        },
        {
          era: 2, upgradeTech: 'civic_theatre',
          landName: '露天剧场', oceanName: '声波礼堂',
          sprite: 'bld_b_theatre', oceanSprite: 'bld_b_ocean_temple',
          desc: '原地升级为恢弘露天剧场，每座跃升至 +7.5% 士气、+3% 士气上限（公民议事额外 +30%）！',
          oceanDesc: '原地升级为深海声波和鸣礼堂，每座跃升至 +7.5% 士气、+3% 士气上限（潮汐议事 +30%）！',
          shortFx: '士气 +7.5% · 上限 +3% (T2)', oceanShortFx: '士气 +7.5% · 上限 +3% (T2)',
          stats: { morale: 7.5, maxMorale: 3 }
        }
      ]
    },
    {
      id: 'fortress', category: 'civic', core: false, era: 1, zone: 'river',
      unlockTech: 'watchtower_tech', baseCost: { lumber: 78, stone: 56, fabric: 4 }, costScale: 1.36,
      tiers: [
        {
          era: 1, upgradeTech: null,
          landName: '木栅哨塔', oceanName: '珊瑚哨塔',
          sprite: 'bld_watchtower', oceanSprite: 'bld_ocean_tower',
          desc: '加固外围并设望哨，每座 +2 卫兵岗位、守家防御 +20%。',
          oceanDesc: '构筑珊瑚警戒阵与礁塔，每座 +2 卫士岗位、守礁防御 +20%。',
          shortFx: '+2 卫兵 · 防御 +20%', oceanShortFx: '+2 卫士 · 防御 +20%',
          stats: { soldierSlots: 2, defBonus: 0.20, armyBonus: 0 }
        },
        {
          era: 2, upgradeTech: 'bronze_levy',
          landName: '石墙兵营', oceanName: '礁甲军营',
          sprite: 'bld_b_barracks', oceanSprite: 'bld_b_ocean_barracks',
          desc: '原地升级为砖石城防与青铜兵营，每座跃升至 +3 甲兵岗位、防卫 +30%、军力 +5%！',
          oceanDesc: '原地升级为玄武礁壁与礁甲军营，每座跃升至 +3 卫士岗位、防卫 +30%、军力 +5%！',
          shortFx: '+3 甲兵 · 防御 +30% · 军力 +5% (T2)', oceanShortFx: '+3 卫士 · 防御 +30% · 军力 +5% (T2)',
          stats: { soldierSlots: 3, defBonus: 0.30, armyBonus: 0.05 }
        },
        {
          era: 3, upgradeTech: 'iron_infantry',
          landName: '铁甲要塞', oceanName: '深海钢堡',
          sprite: 'bld_i_fortress', oceanSprite: 'bld_i_ocean_fortress',
          desc: '原地升级为水泥精钢铸就的铁甲要塞，每座跃升至 +4 军团岗位、防卫 +45%、军力 +8%！',
          oceanDesc: '原地升级为合金钢浇筑的深海钢堡，每座跃升至 +4 卫团岗位、防卫 +45%、军力 +8%！',
          shortFx: '+4 军团 · 防御 +45% · 军力 +8% (T3)', oceanShortFx: '+4 卫团 · 防御 +45% · 军力 +8% (T3)',
          stats: { soldierSlots: 4, defBonus: 0.45, armyBonus: 0.08 }
        }
      ]
    },
    // 青铜时代新增（3）
    {
      id: 'treasury_bank', category: 'civic', core: false, isStorage: true, era: 2, zone: 'center',
      unlockTech: 'coinage', baseCost: { stone: 190, masonry: 14, bronze: 8, gold: 120 }, costScale: 1.38,
      tiers: [
        {
          era: 2, upgradeTech: null,
          landName: '城邦金库', oceanName: '珠贝司库',
          sprite: 'bld_b_bank', oceanSprite: 'bld_b_ocean_market',
          desc: '坚固砖石铸币金库，每座 +2 司库财官、+650 金币上限、全邦税收 +6%。',
          oceanDesc: '玄武厚壁珠贝司库，每座 +2 铭币财官、+650 珠贝上限、全礁邦税收 +6%。',
          shortFx: '+2 财官 · 金限 +650 · 税 +6%', oceanShortFx: '+2 财官 · 库限 +650 · 税 +6%',
          stats: { bankerSlots: 2, goldCap: 650, taxBonus: 0.06 }
        },
        {
          era: 3, upgradeTech: 'mint_reform',
          landName: '帝国铸币厂', oceanName: '深海铭币署',
          sprite: 'bld_i_mint', oceanSprite: 'bld_b_ocean_market',
          desc: '原地升级为标准帝国铸币厂，每座跃升至 +2 财官、+2400 金库上限、税收 +10%！',
          oceanDesc: '原地升级为标准深海铭币署，每座跃升至 +2 财官、+2400 国库上限、税收 +10%！',
          shortFx: '+2 财官 · 金限 +2400 · 税 +10% (T2)', oceanShortFx: '+2 财官 · 库限 +2400 · 税 +10% (T2)',
          stats: { bankerSlots: 2, goldCap: 2400, taxBonus: 0.10 }
        }
      ]
    },
    {
      id: 'harbor_wharf', category: 'civic', core: false, era: 2, zone: 'river',
      unlockTech: 'river_wharf', baseCost: { lumber: 240, stone: 190, bronze: 14, fabric: 10, gold: 220 }, costScale: 1.38,
      tiers: [
        {
          era: 2, upgradeTech: null,
          landName: '河港商栈', oceanName: '洋流商栈',
          sprite: 'bld_b_wharf', oceanSprite: 'bld_b_ocean_wharf',
          desc: '连通邻邦水路的货运码头，每座提供 +2 条被动商路配额与 +1 财官岗位。',
          oceanDesc: '连通邻礁洋流干道的货运站，每座提供 +2 条被动商路配额与 +1 财官岗位。',
          shortFx: '商路 +2 条 · +1 财官', oceanShortFx: '商路 +2 条 · +1 财官',
          stats: { tradeRoutes: 2, bankerSlots: 1, tradeVol: 0.04 }
        },
        {
          era: 3, upgradeTech: 'grand_harbor_tech',
          landName: '帝国大港', oceanName: '洋流总港',
          sprite: 'bld_i_port', oceanSprite: 'bld_i_ocean_port',
          desc: '原地升级为深水帝国大港，每座跃升至 +3 条被动商路、+1 财官、商路运量 +8%！',
          oceanDesc: '原地升级为深海洋流总港，每座跃升至 +3 条被动商路、+1 财官、运量 +8%！',
          shortFx: '商路 +3 条 · 运量 +8% (T2)', oceanShortFx: '商路 +3 条 · 运量 +8% (T2)',
          stats: { tradeRoutes: 3, bankerSlots: 1, tradeVol: 0.08 }
        }
      ]
    },
    {
      id: 'sun_temple', category: 'civic', core: false, era: 2, zone: 'center',
      unlockTech: 'sun_cult', baseCost: { stone: 280, masonry: 24, bronze: 18, gold: 320 }, costScale: 1.42,
      tiers: [
        {
          era: 2, upgradeTech: null,
          landName: '祭司神庙', oceanName: '潮汐圣殿',
          sprite: 'bld_b_temple', oceanSprite: 'bld_b_ocean_temple',
          desc: '庄严的城邦太阳圣殿，每座提供 +2% 全局产出（神权祭司政体下翻倍！）与 +3% 士气。',
          oceanDesc: '庄严的深海潮汐圣殿，每座提供 +2% 全局产出（潮汐祭司政体下翻倍！）与 +3% 士气。',
          shortFx: '全局 +2% · 士气 +3% (上限 6 座加成)', oceanShortFx: '全局 +2% · 士气 +3% (上限 6 座加成)',
          stats: { globalBonus: 0.02, morale: 3 }
        }
      ]
    },
    // 铁器时代新增（6）
    {
      id: 'coal_mine', category: 'resource', core: false, isStorage: true, era: 3, zone: 'quarry',
      unlockTech: 'coal_prospecting', baseCost: { lumber: 280, stone: 340, iron: 16, gold: 480 }, costScale: 1.38,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '煤矿竖井', oceanName: '热泉硫碳井',
          sprite: 'bld_i_coal_mine', oceanSprite: 'bld_i_ocean_furnace',
          desc: '深层采煤竖井，每座自动产 +0.80 煤炭/s、煤矿工 +14%、煤炭上限 +280。',
          oceanDesc: '深海热泉裂隙采碳井，每座自动产 +0.80 硫碳/s、矿员 +14%、硫碳上限 +280。',
          shortFx: '+0.80 煤/s · 采煤 +14% · 上限 +280', oceanShortFx: '+0.80 硫碳/s · 采碳 +14% · 上限 +280',
          stats: { passiveCoal: 0.80, coalBonus: 0.14, coalCap: 280 }
        }
      ]
    },
    {
      id: 'watermill', category: 'industry', core: false, era: 3, zone: 'farm',
      unlockTech: 'mechanical_power', baseCost: { lumber: 320, stone: 360, iron: 22, masonry: 18, gold: 620 }, costScale: 1.38,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '水车磨坊', oceanName: '潮汐轮机站',
          sprite: 'bld_i_watermill', oceanSprite: 'bld_i_ocean_turbine',
          desc: '可在「增粮磨坊 (+16% 粮产)」与「机械动力 (+3 MW)」间自由切换！',
          oceanDesc: '可在「藻园导流 (+16% 藻产)」与「潮汐动力 (+3 MW)」间自由切换！',
          shortFx: '切换：+16% 粮产 ↔ +3 MW 动力', oceanShortFx: '切换：+16% 藻产 ↔ +3 MW 动力',
          stats: { foodModeBonus: 0.16, mwPerSlot: 3 }
        }
      ]
    },
    {
      id: 'observatory', category: 'science', core: false, isStorage: true, era: 3, zone: 'academy',
      unlockTech: 'optical_astronomy', baseCost: { stone: 460, masonry: 28, glass: 16, steel: 14, gold: 1200 }, costScale: 1.40,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '观星天文台', oceanName: '晶镜观潮台',
          sprite: 'bld_i_observatory', oceanSprite: 'bld_i_ocean_observatory',
          desc: '配备精密光学镜组，+1 学者、基础 +400 科学上限；接入学院机械动力后跃升至 +1650 科学上限与 +10% 科学！',
          oceanDesc: '配备耐压热泉晶镜，+1 学者、基础 +400 博物上限；接入潮汐动力后跃升至 +1650 上限与 +10% 博物！',
          shortFx: '+1 学者 · 通电科限 +1650 · 科学 +10%', oceanShortFx: '+1 学者 · 通电博限 +1650 · 博物 +10%',
          stats: { scholarSlots: 1, baseKnowCap: 400, poweredKnowCap: 1650, poweredKnowBonus: 0.10 }
        }
      ]
    },
    {
      id: 'printing_hall', category: 'science', core: false, isStorage: true, era: 3, zone: 'academy',
      unlockTech: 'movable_type', baseCost: { lumber: 380, iron: 28, steel: 18, fabric: 24, gold: 1050 }, costScale: 1.40,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '活字印书坊', oceanName: '声纹铭印厅',
          sprite: 'bld_i_printing', oceanSprite: 'bld_i_ocean_academy',
          desc: '批量刊印学术典籍，每座 +1 学者、+520 科学上限，且每座帝国学院额外带来 +3.5% 协同科学！',
          oceanDesc: '批量复制声纹铭板，每座 +1 学者、+520 博物上限，且每座博物总院带来 +3.5% 协同博物！',
          shortFx: '+1 学者 · 科限 +520 · 学院协同', oceanShortFx: '+1 学者 · 博限 +520 · 总院协同',
          stats: { scholarSlots: 1, knowCap: 520, academySynergy: 0.035 }
        }
      ]
    },
    {
      id: 'glass_foundry', category: 'industry', core: false, era: 3, zone: 'industry', fireRelated: true,
      unlockTech: 'glass_blowing', baseCost: { stone: 360, coal: 160, iron: 20, masonry: 20, gold: 820 }, costScale: 1.38,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '玻璃工坊', oceanName: '热泉晶镜室',
          sprite: 'bld_i_glass', oceanSprite: 'bld_i_ocean_furnace',
          desc: '高温石英熔制透光精镜，每座 +2 工匠、玻璃加工速 +18%、玻璃转化 +5%。',
          oceanDesc: '高温矽砂压铸深海耐压晶镜，每座 +2 工匠、晶镜加工速 +18%、晶镜转化 +5%。',
          shortFx: '+2 工匠 · 玻璃速 +18% · 转化 +5%', oceanShortFx: '+2 工匠 · 晶镜速 +18% · 转化 +5%',
          stats: { artisanSlots: 2, glassSpeed: 0.18, glassYield: 0.05 }
        }
      ]
    },
    {
      id: 'steam_boiler', category: 'industry', core: false, era: 3, zone: 'industry', fireRelated: true,
      unlockTech: 'experimental_steam', baseCost: { steel: 140, iron: 90, masonry: 65, coal: 650, gold: 3200 }, costScale: 1.48,
      tiers: [
        {
          era: 3, upgradeTech: null,
          landName: '实验蒸汽锅炉', oceanName: '热泉超压涡轮',
          sprite: 'bld_i_boiler', oceanSprite: 'bld_i_ocean_boiler',
          desc: '消耗 0.65 煤炭/s 稳定输出 +6 MW 澎湃机械动力，+1 炉工；工业黎明收官必备！',
          oceanDesc: '消耗 0.65 硫碳/s 稳定输出 +6 MW 深海超压动力，+1 炉师；动力黎明收官必备！',
          shortFx: '+6 MW (耗0.65煤/s) · +1 炉工 · 收官必备', oceanShortFx: '+6 MW (耗0.65碳/s) · +1 炉师 · 收官必备',
          stats: { mw: 6, coalPerSec: 0.65, smelterSlots: 1 }
        }
      ]
    }
  ];

  // =========================================================================
  // 6. 88 项著名历史发明连贯科技树（27 石器 + 31 青铜 + 30 铁器 = 88）
  //    所有时代晋升均由真实历史冶金/工艺探索链驱动，三座奇观为可选永久加成！
  // =========================================================================
  const TECHS = [
    // ==================== ERA 1 · 石器时代（27 项） ====================
    // Act 1 (8)
    {
      id: 'club', era: 1, act: 1, name: '奥杜威打制石器',
      prereqs: [], cost: { lumber: 10 },
      desc: '以砾石相互敲击出锋利刃缘，开启最古老的奥杜威石器工具工艺，并开辟河岸猎场。',
      effectTag: '手动采食/采木 +50% · 开辟河岸猎场',
      goalHint: '攒 10 木材研究「奥杜威打制石器」',
      ocean: {
        name: '深礁骨刃打制',
        desc: '削磨坚硬海兽骨与黑曜砾石作为采集与护身器具，并开辟洋流海沟。',
        effectTag: '手动采藻/割木 +50% · 开辟洋流海沟',
        goalHint: '攒 10 巨藻韧木研究「深礁骨刃打制」'
      }
    },
    {
      id: 'bone_tools', era: 1, act: 1, name: '阿舍利手斧与骨器',
      prereqs: ['club'], cost: { food: 22, lumber: 26 },
      desc: '双面精修对称的阿舍利手斧与骨凿刮刀，开始稳定开采石料并开辟矿崖石场。',
      effectTag: '解锁石料 · 开辟矿崖石场 · 手动采集 +25%',
      goalHint: '研究「阿舍利手斧与骨器」解锁石料并开辟矿崖',
      ocean: {
        name: '黑曜贝斧与骨器',
        desc: '双面精磨黑曜岩片与巨贝骨凿，开始开采玄武礁石并开辟岩崖。',
        effectTag: '解锁玄武礁石 · 开辟玄武岩崖 · 手动采集 +25%',
        goalHint: '研究「黑曜贝斧与骨器」解锁礁石并开辟岩崖'
      }
    },
    {
      id: 'fire', era: 1, act: 1, name: '可控用火与火塘', fireRelated: true,
      prereqs: ['bone_tools'], cost: { lumber: 44, stone: 30 },
      desc: '以石圈筑起可控火塘，掌握熟食、取暖与驱兽技艺，稳住寒季并大幅省粮。',
      effectTag: '士气 +6% · 口粮消耗 -10% · 寒冬保暖',
      goalHint: '研究「可控用火与火塘」稳住寒季与士气',
      ocean: {
        name: '热泉温槽导引',
        desc: '用玄武岩槽引流温暖海底热泉供暖保鲜，提升礁群士气并省下口粮。',
        effectTag: '士气 +6% · 口粮消耗 -10% · 寒流保暖',
        goalHint: '研究「热泉温槽导引」稳住寒流与士气'
      }
    },
    {
      id: 'shelter', era: 1, act: 1, name: '新石器定居茅舍',
      prereqs: ['bone_tools'], cost: { lumber: 46, stone: 34 },
      desc: '立柱覆草筑起定居茅舍，突破营地 1 人基础上限，迎来人口繁衍与分工。',
      effectTag: '解锁简易窝棚，突破 1 人上限并开启人口增长',
      goalHint: '研究「新石器定居茅舍」兴建居所扩充人口',
      ocean: {
        name: '浅礁定居岩穴',
        desc: '在浅礁岩坡筑起遮挡暗流的居穴，突破营心 1 人基础上限，迎来族群繁衍。',
        effectTag: '解锁浅礁居穴，突破 1 人上限并开启族群增长',
        goalHint: '研究「浅礁定居岩穴」扩建礁穴增加人口'
      }
    },
    {
      id: 'basketry', era: 1, act: 1, name: '绳纹编篮储食',
      prereqs: ['shelter'], cost: { food: 54, lumber: 62, stone: 40 },
      desc: '用柔韧藤条编织绳纹背篓与储筐，提升携带量并拓宽初期基础储量上限。',
      effectTag: '食/木/石基础上限 +35 · 手动采集 +25%',
      goalHint: '研究「绳纹编篮储食」扩大储量并加速采集',
      ocean: {
        name: '巨藻编囊储鲜',
        desc: '用坚韧海藻编成背囊与浮篮，提高采集载量并拓宽初期礁储上限。',
        effectTag: '藻/韧木/礁石上限 +35 · 手动采集 +25%',
        goalHint: '研究「巨藻编囊储鲜」扩大礁储并加速采集'
      }
    },
    {
      id: 'herbalism', era: 1, act: 1, name: '本草草药辨识',
      prereqs: ['shelter'], cost: { food: 60, lumber: 50, stone: 32 },
      desc: '总结百草疗伤退热经验，加快族群繁衍并减轻外敌袭扰造成的损失。',
      effectTag: '人口增长 +15% · 袭扰损失 -15%',
      goalHint: '研究「本草草药辨识」守护族人康健',
      ocean: {
        name: '共生药藻辨识',
        desc: '辨识疗伤共生海藻与海绵分泌物，加快繁衍并降低袭扰伤损。',
        effectTag: '人口增长 +15% · 袭扰损失 -15%',
        goalHint: '研究「共生药藻辨识」守护礁群康健'
      }
    },
    {
      id: 'sundial', era: 1, act: 1, name: '巨石日晷与回归年',
      prereqs: ['fire', 'shelter'], cost: { lumber: 72, stone: 76 },
      desc: '立石观影测定二至二分与回归年节气，开启系统化的知识积累与四季历法。',
      effectTag: '解锁知识与历法 · 基础 +0.38 知识/s',
      goalHint: '研究「巨石日晷与回归年」开启知识积累',
      ocean: {
        name: '潮汐石标与大潮历',
        desc: '立起玄武石标观测大潮与洋流节律，开启潮汐铭典与四季历法。',
        effectTag: '解锁潮汐铭典 · 基础 +0.38 铭典/s',
        goalHint: '研究「潮汐石标与大潮历」开启潮汐铭典'
      }
    },
    {
      id: 'farming', era: 1, act: 1, name: '新月沃地原始农耕',
      prereqs: ['shelter', 'basketry'], cost: { food: 58, lumber: 68, stone: 44 },
      desc: '驯化野生禾谷留种播撒，在新月沃地般的河谷沃土开启定居农耕革命。',
      effectTag: '开辟农田沃土 · 解锁开垦农田',
      goalHint: '研究「新月沃地原始农耕」开辟农田沃土',
      ocean: {
        name: '潮坪巨藻贝类养殖',
        desc: '选育丰产巨藻与双壳贝苗，开辟潮汐礁坪并建立稳定的深海粮产。',
        effectTag: '开辟潮汐礁坪 · 解锁潮汐藻贝田',
        goalHint: '研究「潮坪巨藻贝类养殖」开辟潮汐礁坪'
      }
    },

    // Act 2 (9)
    {
      id: 'stone_axe', era: 1, act: 2, name: '新石器磨制石斧',
      prereqs: ['shelter'], cost: { lumber: 60, stone: 54 },
      desc: '将石刃精细通体磨光并装柄绑紧，正式设立林木工岗位与伐木营地。',
      effectTag: '解锁伐木营地与林木工岗位',
      goalHint: '研究「新石器磨制石斧」稳定自动产木',
      ocean: {
        name: '深海磨制玄武刃',
        desc: '通体磨光锋利玄武割刃，设立巨藻采工岗位与巨藻采割棚。',
        effectTag: '解锁巨藻采割棚与巨藻采工岗位',
        goalHint: '研究「深海磨制玄武刃」自动采割巨藻'
      }
    },
    {
      id: 'quarrying', era: 1, act: 2, name: '燧石与黑曜石采掘',
      prereqs: ['bone_tools', 'shelter'], cost: { lumber: 64, stone: 64 },
      desc: '沿岩层节理系统开凿燧石、黑曜石与大块建筑石料，解锁采石坑与石工。',
      effectTag: '解锁采石坑与石工岗位',
      goalHint: '研究「燧石与黑曜石采掘」稳定产石',
      ocean: {
        name: '裂礁玄武黑曜采掘',
        desc: '借热胀冷缩与石楔撬裂玄武岩壁，稳定采掘优质礁石与黑曜片。',
        effectTag: '解锁玄武采礁坑与采礁工岗位',
        goalHint: '研究「裂礁玄武黑曜采掘」稳定产礁石'
      }
    },
    {
      id: 'storage', era: 1, act: 2, name: '干栏式仓储棚屋',
      prereqs: ['sundial', 'farming'], cost: { lumber: 112, stone: 100, knowledge: 40 },
      desc: '架高立柱修建通风防潮的干栏式粮仓与储物棚，突破储量上限并减轻腐败。',
      effectTag: '解锁储物棚与架空粮仓（可原地升级三代）',
      goalHint: '研究「干栏式仓储棚屋」突破容量上限',
      ocean: {
        name: '冷流礁窖与珊瑚储洞',
        desc: '开凿珊瑚储洞与冷流储鲜窖，突破初期上限并大幅降低贝肉损耗。',
        effectTag: '解锁珊瑚储洞与冷流储鲜窖（可原地升级三代）',
        goalHint: '研究「冷流礁窖与珊瑚储洞」突破容量上限'
      }
    },
    {
      id: 'cordage', era: 1, act: 2, name: '麻绳结网工艺',
      prereqs: ['farming', 'stone_axe'], cost: { food: 92, lumber: 105, knowledge: 48 },
      desc: '搓捻植物韧皮纤维与兽皮制成粗索渔网，解锁毛皮、绳网织物与渔猎营棚。',
      effectTag: '解锁毛皮、绳网织物与渔猎营棚',
      goalHint: '研究「麻绳结网工艺」解锁毛皮与渔猎',
      ocean: {
        name: '巨藻绞绳结网术',
        desc: '绞合柔韧巨藻细丝与海兽韧皮，解锁海兽韧皮、藻网与洋流捕捞站。',
        effectTag: '解锁海兽韧皮、海藻绳网与捕捞站',
        goalHint: '研究「巨藻绞绳结网术」解锁韧皮与捕捞'
      }
    },
    {
      id: 'oral_tradition', era: 1, act: 2, name: '部落口述史诗',
      prereqs: ['sundial'], cost: { food: 98, stone: 102, knowledge: 66 },
      desc: '围绕长老火塘吟诵部族谱系、农时与技艺史诗，解锁学者与首组文明理念分岔！',
      effectTag: '解锁长老火塘、学者岗位与理念分岔 ①',
      goalHint: '研究「部落口述史诗」建火塘增知识上限',
      ocean: {
        name: '深海声纹史诗记事',
        desc: '在热泉议事礁以声波与铭石传承技艺史诗，解锁议事礁、学者与理念分岔 ①！',
        effectTag: '解锁热泉议事礁、学者岗位与理念分岔 ①',
        goalHint: '研究「深海声纹史诗记事」建议事礁增上限'
      }
    },
    {
      id: 'workshop_tech', era: 1, act: 2, name: '专业化器作工坊',
      prereqs: ['quarrying', 'cordage'], cost: { lumber: 150, stone: 145, knowledge: 88 },
      desc: '分工设立专业化器作工坊，让百工匠师批量打磨石器骨具与建筑构件。',
      effectTag: '解锁石器工坊、石器骨具与工匠岗位',
      goalHint: '研究「专业化器作工坊」开启自动加工',
      ocean: {
        name: '深海专业礁石工室',
        desc: '建立深海专业器作室，解锁深海工匠自动打磨骨礁工具与压坯构件。',
        effectTag: '解锁礁石工坊、骨礁工具与工匠岗位',
        goalHint: '研究「深海专业礁石工室」开启自动加工'
      }
    },
    {
      id: 'pottery', era: 1, act: 2, name: '快轮制陶与彩陶', fireRelated: true,
      prereqs: ['fire', 'workshop_tech'], cost: { stone: 175, lumber: 135, knowledge: 115 },
      desc: '发明旋转陶轮并掌握控温烧造彩陶与砖坯技术，解锁核心砌材「陶砖石坯」。',
      effectTag: '解锁陶砖石坯（后续进化为烧制砖石与水泥）',
      goalHint: '研究「快轮制陶与彩陶」解锁建筑砌材',
      ocean: {
        name: '热泉矿泥高压压坯',
        desc: '以热泉矿泥与玄武岩粉高压定型，解锁核心建筑砌材「礁泥石坯」。',
        effectTag: '解锁礁泥石坯（后续进化为玄武砖与水泥）',
        goalHint: '研究「热泉矿泥高压压坯」解锁深海砌材'
      }
    },
    {
      id: 'weaving', era: 1, act: 2, name: '原始纺轮与亚麻织布',
      prereqs: ['cordage', 'workshop_tech'], cost: { lumber: 150, furs: 72, fabric: 6, knowledge: 128 },
      desc: '推广陶制纺轮与原始织架精编亚麻织物，提升织物转化率并改善族人衣着。',
      effectTag: '解锁织布坊 · 织物产出 +10%',
      goalHint: '研究「原始纺轮与亚麻织布」建织布坊增产织物',
      ocean: {
        name: '深海纺轮与藻丝密织',
        desc: '设立藻网织室以旋轮精编发光藻丝，提高藻网转化并改善礁群生活。',
        effectTag: '解锁藻网织室 · 藻网产出 +10%',
        goalHint: '研究「深海纺轮与藻丝密织」建织室增产藻网'
      }
    },
    {
      id: 'watchtower_tech', era: 1, act: 2, name: '部落木栅哨望台',
      prereqs: ['cordage', 'stone_axe'], cost: { lumber: 160, stone: 120, fabric: 6, knowledge: 118 },
      desc: '环绕聚落竖立木栅与高台哨望，训练常备部落守卫并派出野外探路队！',
      effectTag: '解锁木栅哨塔、卫兵岗位与探路队',
      goalHint: '研究「部落木栅哨望台」防备袭扰并派探路队',
      ocean: {
        name: '浅礁珊瑚哨望阵',
        desc: '构筑珊瑚哨塔、训练常备礁卫并开启深海海沟探路队任务！',
        effectTag: '解锁珊瑚哨塔、卫士岗位与海沟探路',
        goalHint: '研究「浅礁珊瑚哨望阵」防备袭扰并派探路队'
      }
    },

    // Act 3 (10) —— 真实历史红铜→高温陶窑还原→砷铜/锡铜配比试炼→青铜黎明！
    {
      id: 'animal_taming', era: 1, act: 3, name: '新石器家畜驯化',
      prereqs: ['farming', 'cordage'], cost: { food: 245, lumber: 190, fabric: 10, knowledge: 175 },
      desc: '将野生羊牛圈养驯化为温顺家畜，稳定产出肉乳与毛皮并扩充粮限。',
      effectTag: '解锁驯化畜栏（自动产粮与毛皮）',
      goalHint: '研究「新石器家畜驯化」建畜栏稳供毛皮与粮',
      ocean: {
        name: '温顺海兽与巨贝驯养',
        desc: '围礁驯养温顺海兽与巨贝，稳定供应藻贝与海兽韧皮。',
        effectTag: '解锁深海养殖栏（自动产藻贝与韧皮）',
        goalHint: '研究「温顺海兽与巨贝驯养」建养殖栏稳供韧皮'
      }
    },
    {
      id: 'irrigation_tech', era: 1, act: 3, name: '两河引水沟渠',
      prereqs: ['farming', 'workshop_tech'], cost: { stone: 235, lumber: 190, tools: 10, knowledge: 195 },
      desc: '开挖纵横引水沟渠将河水引入旱田，令食源大幅稳产并显著抵御酷旱。',
      effectTag: '解锁灌溉水渠（可原地升级为高架石渠）',
      goalHint: '研究「两河引水沟渠」修建水渠增产粮食',
      ocean: {
        name: '深海暖流导引槽渠',
        desc: '开凿海底洋流导流槽润泽藻坪，大幅提升藻贝收成并抗贫营养期。',
        effectTag: '解锁洋流导流渠（可原地升级为暖流干渠）',
        goalHint: '研究「深海暖流导引槽渠」修建渠槽增产藻贝'
      }
    },
    {
      id: 'longhouse_tech', era: 1, act: 3, name: '新石器木石长屋',
      prereqs: ['storage', 'workshop_tech'], cost: { lumber: 280, stone: 245, tools: 12, fabric: 10, knowledge: 225 },
      desc: '掌握重梁立柱与石基多室营造法，建成宽敞坚固的新石器氏族长屋。',
      effectTag: '解锁木石长屋（后续升级为柱廊庭院与帝国公寓）',
      goalHint: '研究「新石器木石长屋」大幅扩充人口上限',
      ocean: {
        name: '多室玄武珊瑚大穴',
        desc: '掌握巨藻桁架与玄武拱顶多室营造法，建造大型珊瑚大穴。',
        effectTag: '解锁珊瑚大穴（后续升级为拱顶礁宅与钢骨礁厦）',
        goalHint: '研究「多室玄武珊瑚大穴」大幅扩充人口上限'
      }
    },
    {
      id: 'totem_rite', era: 1, act: 3, name: '巨石历法祭礼',
      prereqs: ['oral_tradition', 'pottery'], cost: { stone: 275, lumber: 220, masonry: 11, knowledge: 255 },
      desc: '围绕历法石柱举行四季祭典，凝聚全族意志并开启石器理念分岔 ②。',
      effectTag: '解锁图腾广场与石器理念分岔 ②',
      goalHint: '研究「巨石历法祭礼」提升士气与士气上限',
      ocean: {
        name: '潮汐圣碑共振礼制',
        desc: '立起族群铭文圣石与共鸣礁台，凝聚礁心并开启深海理念分岔 ②。',
        effectTag: '解锁圣石礁台与深海理念分岔 ②',
        goalHint: '研究「潮汐圣碑共振礼制」提升士气与士气上限'
      }
    },
    {
      id: 'barter_post', era: 1, act: 3, name: '黑曜石易物集市',
      prereqs: ['pottery', 'weaving'], cost: { lumber: 300, stone: 275, masonry: 12, fabric: 12, knowledge: 290 },
      desc: '以珍稀黑曜石与彩陶为媒介辟出跨氏族易物市集，为未来城邦商贸奠基。',
      effectTag: '解锁易物市集与以物易物（后续升级为城邦集市）',
      goalHint: '研究「黑曜石易物集市」调剂稀缺物资',
      ocean: {
        name: '浅礁黑曜易货台',
        desc: '以黑曜岩片与发光藻网辟出礁群公共交易台，开启以物易物。',
        effectTag: '解锁浅礁易货台与以物易物（后续升级为易货广场）',
        goalHint: '研究「浅礁黑曜易货台」调剂稀缺物资'
      }
    },
    {
      id: 'prospecting', era: 1, act: 3, name: '天然红铜冷锻与退火',
      prereqs: ['quarrying', 'workshop_tech', 'oral_tradition'], cost: { stone: 350, lumber: 260, tools: 15, knowledge: 375 },
      desc: '【青铜探索 ①】发掘自然铜块并摸索冷锤塑形与加热退火工艺，正式踏出金属冶炼第一步！',
      effectTag: '解锁铜矿、露天铜矿与金属矿工 · 开启青铜探索链',
      goalHint: '研究「天然红铜冷锻与退火」开采首批金属矿脉',
      ocean: {
        name: '热泉自然铜冷锻工艺',
        desc: '【深海青铜探索 ①】沿热泉烟囱采集自然铜块并摸索锤锻退火，开启深海金属冶炼第一步！',
        effectTag: '解锁热泉铜矿、矿口与热泉矿员 · 开启青铜探索链',
        goalHint: '研究「热泉自然铜冷锻工艺」开采首批深海金属'
      }
    },
    {
      id: 'megalith_plan', era: 1, act: 3, name: '巨石阵星轨蓝图', optionalWonder: true,
      prereqs: ['totem_rite', 'prospecting'], cost: { stone: 320, lumber: 240, masonry: 14, tools: 12, knowledge: 385 },
      desc: '筹划四阶可选奇观「巨石星阵」（不卡时代晋升），落成后永久矗立城中并提供丰厚全局祝福！',
      effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
      goalHint: '可选：研究「巨石阵星轨蓝图」修建巨石星阵获取永久加成',
      ocean: {
        name: '潮汐玄武巨碑蓝图',
        desc: '筹划四阶可选奇观「潮汐玄武巨碑」（不卡时代晋升），落成后永久矗立礁心并提供全局祝福！',
        effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
        goalHint: '可选：研究「潮汐玄武巨碑蓝图」修建潮汐巨碑获取永久加成'
      }
    },
    {
      id: 'high_kiln', era: 1, act: 3, name: '孔雀石高温陶窑还原', fireRelated: true,
      prereqs: ['pottery', 'prospecting'], cost: { stone: 495, copper: 235, masonry: 24, tools: 20, knowledge: 580 },
      desc: '【青铜探索 ②】改良彩陶窑炉与强力鼓风道，在千度高温下将翠绿孔雀石还原炼出液态红铜！',
      effectTag: '解锁高温陶窑（可原地升级三代） · 开启配比试炼',
      goalHint: '研究「孔雀石高温陶窑还原」并建造高温陶窑',
      ocean: {
        name: '热泉富铜高压熔腔',
        desc: '【深海青铜探索 ②】以玄武岩构筑高压热泉熔腔，从富铜矿砂中稳定还原出高纯红铜！',
        effectTag: '解锁热泉高温腔（可原地升级三代） · 开启配比试炼',
        goalHint: '研究「热泉富铜高压熔腔」并建造热泉高温腔'
      }
    },
    {
      id: 'alloy_ratio_trials', era: 1, act: 3, name: '砷铜与锡铜配比试炼', fireRelated: true,
      prereqs: ['high_kiln'], cost: { stone: 650, copper: 370, masonry: 34, tools: 27, knowledge: 740 },
      desc: '【青铜探索 ③】反复熔融试验不同伴生矿的掺杂比例，权衡硬度与脆性，终获约一成锡铜的黄金青铜配方！',
      effectTag: '铜矿 +10% · 工具与砌材转化 +6% · 通往青铜时代最后一步',
      goalHint: '研究「砷铜与锡铜配比试炼」破译最佳青铜合金配比',
      ocean: {
        name: '深海铜锡合金配比试炼',
        desc: '【深海青铜探索 ③】反复压熔试验海岭伴生矿的掺杂比例，权衡耐蚀与韧性，终获黄金青铜配方！',
        effectTag: '热泉铜 +10% · 礁具与砌材转化 +6% · 通往青铜时代最后一步',
        goalHint: '研究「深海铜锡合金配比试炼」破译最佳深海青铜配比'
      }
    },
    {
      id: 'dawn_of_bronze', era: 1, act: 3, name: '合范铸铜 · 青铜时代黎明',
      prereqs: ['high_kiln', 'alloy_ratio_trials'],
      extraReq: { buildings: { smelter: 1, metal_mine: 1 } },
      cost: { stone: 840, copper: 490, masonry: 46, tools: 36, knowledge: 880 },
      desc: '【青铜探索 ④】掌握双合石范浇铸工艺，将熔融青铜浇铸成锋利斧戈与重器，聚落原地晋升为第 2 时代·青铜城邦（零清零）！',
      effectTag: '★ 原地晋升第 2 时代·青铜时代（全部人口/建筑/资源完整保留！）',
      goalHint: '建好高温陶窑与露天铜矿后，研究「合范铸铜 · 青铜时代黎明」晋升青铜时代！',
      ocean: {
        name: '热泉合铸 · 深海青铜黎明',
        desc: '【深海青铜探索 ④】掌握耐压合模铸造工艺，将深海青铜批量成型为耐蚀重器，礁群原地晋升为第 2 时代·深海礁邦（零清零）！',
        effectTag: '★ 原地晋升第 2 时代·深海青铜时代（全部人口/建筑/资源完整保留！）',
        goalHint: '建好热泉高温腔与铜矿口后，研究「热泉合铸 · 深海青铜黎明」晋升青铜时代！'
      }
    },

    // ==================== ERA 2 · 青铜时代（31 项） ====================
    // Act 1 (9)
    {
      id: 'tin_prospecting', era: 2, act: 1, name: '锡石矿脉勘探',
      prereqs: ['dawn_of_bronze'], cost: { stone: 440, copper: 240, tools: 16, knowledge: 640 },
      desc: '沿河谷与山脉系统探寻珍贵锡石矿脉，将既有露天铜矿原地升级为「铜锡双矿井」！',
      effectTag: '解锁锡矿 · 原地升级所有金属矿 → T2 铜锡双矿井',
      goalHint: '研究「锡石矿脉勘探」解锁锡矿并升级矿井',
      ocean: {
        name: '海岭锡砂矿脉勘探',
        desc: '沿海底海岭探明稀有锡砂沉积脉，将既有热泉铜矿口原地升级为「海岭铜锡矿」！',
        effectTag: '解锁海岭锡砂 · 原地升级金属矿 → T2 海岭铜锡矿',
        goalHint: '研究「海岭锡砂矿脉勘探」解锁锡砂并升级矿口'
      }
    },
    {
      id: 'bronze_smelting', era: 2, act: 1, name: '双釜合铸青铜法', fireRelated: true,
      prereqs: ['tin_prospecting'], cost: { copper: 310, tin: 160, masonry: 20, knowledge: 740 },
      desc: '设立铜锡分熔、双釜合浇的规整铸坊，将高温陶窑原地升级为「青铜铸坊」并开启炉工！',
      effectTag: '解锁青铜锭与炉工 · 原地升级陶窑 → T2 青铜铸坊',
      goalHint: '研究「双釜合铸青铜法」开启青铜锭量产',
      ocean: {
        name: '双腔热泉压铸青铜法',
        desc: '掌握热泉铜与海岭锡砂双腔高压铸合，将高温腔原地升级为「深海青铜铸室」！',
        effectTag: '解锁深海青铜锭与炉师 · 原地升级高温腔 → T2 青铜铸室',
        goalHint: '研究「双腔热泉压铸青铜法」开启深海青铜铸造'
      }
    },
    {
      id: 'brick_firing', era: 2, act: 1, name: '巴比伦窑砖工艺', fireRelated: true,
      prereqs: ['dawn_of_bronze'], cost: { stone: 460, lumber: 340, masonry: 18, knowledge: 680 },
      desc: '效法两河模压高温窑砖工艺，将既有粮仓与工坊原地升级为 T2，石坯进化为「烧制砖石」！',
      effectTag: '原地升级粮仓/工坊 → T2 · 石坯进化为烧制砖石',
      goalHint: '研究「巴比伦窑砖工艺」原地升级粮仓与工坊',
      ocean: {
        name: '热泉高压凝结玄武砖',
        desc: '普及热泉高压凝砖工艺，将冷窖与礁坊原地升级为 T2，石坯进化为「凝结玄武砖」！',
        effectTag: '原地升级冷窖/礁坊 → T2 · 石坯进化为凝结玄武砖',
        goalHint: '研究「热泉高压凝结玄武砖」原地升级冷窖与礁坊'
      }
    },
    {
      id: 'brick_housing', era: 2, act: 1, name: '恰塔尔休于夯砖民居',
      prereqs: ['brick_firing'], cost: { stone: 500, lumber: 380, masonry: 24, knowledge: 820 },
      desc: '以规整夯砖连片筑起坚固城邦民宅，将既有全部简易窝棚原地升级为「夯砖民居」（+2→+3 人）！',
      effectTag: '原地升级所有窝棚 → T2 夯砖民居（+3 人口/座）',
      goalHint: '研究「恰塔尔休于夯砖民居」原地升级全部民居！',
      ocean: {
        name: '深海珊瑚砖拱民居',
        desc: '以珊瑚砖全面加固礁穴居室，将既有全部浅礁居穴原地升级为「珊瑚民居」（+2→+3 人）！',
        effectTag: '原地升级所有礁穴 → T2 珊瑚民居（+3 人口/座）',
        goalHint: '研究「深海珊瑚砖拱民居」原地升级全部礁穴！'
      }
    },
    {
      id: 'bronze_plough', era: 2, act: 1, name: '美索不达米亚青铜深犁',
      prereqs: ['bronze_smelting'], cost: { food: 520, lumber: 400, bronze: 18, knowledge: 880 },
      desc: '以青铜犁铧配畜力深耕肥沃冲积平原，将既有农田原地升级为「灌溉庄园」，工具进化为青铜农具件！',
      effectTag: '原地升级农田 → T2 灌溉庄园 · 工具进化为青铜农具件',
      goalHint: '研究「美索不达米亚青铜深犁」原地升级全部农田',
      ocean: {
        name: '耐蚀青铜礁坪翻耙',
        desc: '打造耐蚀青铜翻耙整修礁坪，将既有藻贝田原地升级为「梯级藻贝田」，器具进化为青铜礁具！',
        effectTag: '原地升级藻田 → T2 梯级藻贝田 · 器具进化为青铜礁具',
        goalHint: '研究「耐蚀青铜礁坪翻耙」原地升级全部藻田'
      }
    },
    {
      id: 'bronze_sawmill', era: 2, act: 1, name: '埃及青铜木工锯',
      prereqs: ['bronze_smelting'], cost: { lumber: 500, stone: 360, bronze: 16, knowledge: 860 },
      desc: '铸造带齿青铜长锯与精准榫卯工具，将既有伐木营地原地升级为「大型锯木厂」。',
      effectTag: '原地升级伐木营地 → T2 大型锯木厂',
      goalHint: '研究「埃及青铜木工锯」升级建材生产',
      ocean: {
        name: '耐蚀青铜巨藻割刃',
        desc: '普及耐蚀青铜割刃与滑轮组，将既有巨藻采割棚原地升级为「巨藻成材室」。',
        effectTag: '原地升级采割棚 → T2 巨藻成材室',
        goalHint: '研究「耐蚀青铜巨藻割刃」升级韧木生产'
      }
    },
    {
      id: 'clay_tablets', era: 2, act: 1, name: '苏美尔楔形文字',
      prereqs: ['dawn_of_bronze', 'brick_firing'], cost: { stone: 520, masonry: 24, knowledge: 840 },
      desc: '以芦苇管在湿泥板上压刻楔形文字记录税账、法典与星历，将长老火塘原地升级为「泥板书库」！',
      effectTag: '原地升级长老火塘 → T2 泥板书库（+2学者 · 科限+440）',
      goalHint: '研究「苏美尔楔形文字」原地升级书库突破知识上限！',
      ocean: {
        name: '深海玄武铭文石板',
        desc: '以细密刻纹在玄武薄板上镌录法典与海图，将既有议事礁原地升级为「潮汐铭典馆」！',
        effectTag: '原地升级议事礁 → T2 潮汐铭典馆（+2学者 · 限+440）',
        goalHint: '研究「深海玄武铭文石板」原地升级铭典馆突破上限！'
      }
    },
    {
      id: 'coinage', era: 2, act: 1, name: '吕底亚琥珀金币',
      prereqs: ['bronze_smelting', 'clay_tablets'], cost: { copper: 360, tin: 200, bronze: 22, knowledge: 1080 },
      desc: '铸造加盖官方徽记的标准化金属钱币，开启金币国库、城邦金库、司库财官与 0%–40% 税率调节！',
      effectTag: '解锁金币国库、城邦金库、财官与税率滑块',
      goalHint: '研究「吕底亚琥珀金币」开启税收与国库体系',
      ocean: {
        name: '深海珠贝合金铸币',
        desc: '规范深海珠贝合金标准币，开启珠贝国库、珠贝司库、铭币财官与 0%–40% 税率调节！',
        effectTag: '解锁珠贝国库、珠贝司库、财官与税率滑块',
        goalHint: '研究「深海珠贝合金铸币」开启税收与国库体系'
      }
    },
    {
      id: 'agora_market', era: 2, act: 1, name: '雅典阿哥拉集市法',
      prereqs: ['coinage'], cost: { stone: 600, masonry: 26, gold: 220, knowledge: 1200 },
      desc: '效法阿哥拉广场立下市集衡器与商税律令，将易物市集原地升级为「城邦集市」并开启 4:1 金币买卖！',
      effectTag: '原地升级易物市集 → T2 城邦集市 · 开启 4:1 金币市场',
      goalHint: '研究「雅典阿哥拉集市法」开启金币市场买卖',
      ocean: {
        name: '暖流易货广场规约',
        desc: '立下深海广场交易规约，将既有浅礁易货台原地升级为「暖流易货广场」并开启 4:1 珠贝买卖！',
        effectTag: '原地升级易货台 → T2 暖流易货广场 · 开启 4:1 珠贝市场',
        goalHint: '研究「暖流易货广场规约」开启珠贝市场买卖'
      }
    },

    // Act 2 (10)
    {
      id: 'loom_weaving', era: 2, act: 2, name: '竖式织机与紫染精纺',
      prereqs: ['brick_firing', 'bronze_plough'], cost: { lumber: 620, furs: 220, fabric: 18, gold: 290, knowledge: 1320 },
      desc: '改良重锤竖式织机并掌握骨螺紫染工艺，将织布坊原地升级为「精纺染坊」，进化为「精纺织物」！',
      effectTag: '原地升级织布坊 → T2 精纺染坊 · 进化为精纺织物',
      goalHint: '研究「竖式织机与紫染精纺」升级织坊与织物',
      ocean: {
        name: '深海竖机与发光藻锦',
        desc: '改良深海发光藻丝竖式密织机，将藻网织室升级为「发光藻锦坊」，进化为「发光藻锦」！',
        effectTag: '原地升级藻网织室 → T2 发光藻锦坊 · 进化为发光藻锦',
        goalHint: '研究「深海竖机与发光藻锦」升级织室与藻锦'
      }
    },
    {
      id: 'standard_weights', era: 2, act: 2, name: '尼普尔统一度量衡',
      prereqs: ['coinage', 'agora_market'], cost: { stone: 680, bronze: 26, gold: 380, knowledge: 1440 },
      desc: '以标准青铜砝码与铜尺统一全邦度量衡，将储物棚原地升级为「砖石货栈」并省采购费 6%！',
      effectTag: '原地升级储物棚 → T2 砖石货栈 · 采购省 6%',
      goalHint: '研究「尼普尔统一度量衡」扩容全邦货栈',
      ocean: {
        name: '海邦统一压重度量衡',
        desc: '全礁邦统一容积与压重标准，将珊瑚储洞原地升级为「玄武货栈」并省采购费 6%！',
        effectTag: '原地升级珊瑚储洞 → T2 玄武货栈 · 采购省 6%',
        goalHint: '研究「海邦统一压重度量衡」扩容全礁货栈'
      }
    },
    {
      id: 'masonry_engineering', era: 2, act: 2, name: '迈锡尼巨石垒砌术',
      prereqs: ['brick_firing', 'bronze_sawmill'], cost: { stone: 740, masonry: 30, bronze: 24, gold: 350, knowledge: 1500 },
      desc: '掌握严丝合缝的巨石切割与叠涩拱门工法，将采石坑原地升级为「大型石矿场」，全建筑造价 -4%！',
      effectTag: '原地升级采石坑 → T2 大型石矿场 · 建筑造价 -4%',
      goalHint: '研究「迈锡尼巨石垒砌术」强化采石并省建费',
      ocean: {
        name: '深海玄武巨石榫卯术',
        desc: '完善玄武条石榫卯互锁工法，将采礁坑原地升级为「深海玄武采场」，全营建造价 -4%！',
        effectTag: '原地升级采礁坑 → T2 深海玄武采场 · 营建造价 -4%',
        goalHint: '研究「深海玄武巨石榫卯术」强化采礁并省建费'
      }
    },
    {
      id: 'city_charter', era: 2, act: 2, name: '《汉谟拉比法典》',
      prereqs: ['coinage', 'clay_tablets'], cost: { stone: 700, masonry: 32, fabric: 20, gold: 460, knowledge: 1640 },
      desc: '镌刻玄武岩柱成文法典，确立城邦权责、契约与行政秩序，解锁 4 大青铜政体与理念分岔 ①！',
      effectTag: '解锁 4 大青铜政体与青铜理念分岔 ①',
      goalHint: '研究「《汉谟拉比法典》」确立城邦政体',
      ocean: {
        name: '《深海礁邦成文法典》',
        desc: '在黑玄武巨柱镌刻礁邦成文法典，终结松散共治，解锁 4 大深海政体与理念分岔 ①！',
        effectTag: '解锁 4 大深海政体与青铜理念分岔 ①',
        goalHint: '研究「《深海礁邦成文法典》」确立礁邦政体'
      }
    },
    {
      id: 'river_wharf', era: 2, act: 2, name: '腓尼基河港与桨船',
      prereqs: ['agora_market', 'bronze_sawmill'], cost: { lumber: 780, stone: 640, bronze: 30, fabric: 22, gold: 520, knowledge: 1740 },
      desc: '效法腓尼基人修建深水河港与龙骨商船，开启持续自动运货的「被动商路」系统！',
      effectTag: '解锁河港商栈与被动商路系统',
      goalHint: '研究并建造「河港商栈」开通被动商路',
      ocean: {
        name: '深海洋流商栈与潜舟',
        desc: '沿深海洋流干道兴建商舟转运码头与流线货舟，开启持续自动运货的「被动商路」系统！',
        effectTag: '解锁洋流商栈与被动商路系统',
        goalHint: '研究并建造「洋流商栈」开通被动商路'
      }
    },
    {
      id: 'bronze_levy', era: 2, act: 2, name: '苏美尔青铜甲兵制',
      prereqs: ['bronze_smelting', 'city_charter'], cost: { stone: 740, bronze: 38, masonry: 32, gold: 580, knowledge: 1860 },
      desc: '按户籍征召配盾持矛的青铜常备甲兵，将哨塔原地升级为「石墙兵营」并开启 3 大邻邦外交！',
      effectTag: '原地升级哨塔 → T2 石墙兵营 · 开启 3 邻邦外交',
      goalHint: '研究「苏美尔青铜甲兵制」开启周边列邦经略',
      ocean: {
        name: '海邦礁甲常备军制',
        desc: '编练礁甲卫士并将珊瑚哨塔原地升级为「礁甲军营」，开启周边 3 大礁邦外交与征伐！',
        effectTag: '原地升级哨塔 → T2 礁甲军营 · 开启 3 邻礁外交',
        goalHint: '研究「海邦礁甲常备军制」开启周边礁邦经略'
      }
    },
    {
      id: 'stone_aqueduct', era: 2, act: 2, name: '坎儿井与高架石渠',
      prereqs: ['masonry_engineering', 'bronze_plough'], cost: { stone: 860, masonry: 36, bronze: 32, gold: 620, knowledge: 1980 },
      desc: '开凿暗渠坎儿井并架起石砌高架输水渠，将既有灌溉水渠原地升级为「石砌高架水渠」！',
      effectTag: '原地升级灌溉水渠 → T2 石砌高架水渠',
      goalHint: '研究「坎儿井与高架石渠」大幅抬升粮产',
      ocean: {
        name: '承压玄武暖流干渠',
        desc: '以玄武石管跨越海谷精准输送暖流，将导流渠原地升级为「承压暖流干渠」！',
        effectTag: '原地升级导流渠 → T2 承压暖流干渠',
        goalHint: '研究「承压玄武暖流干渠」大幅抬升藻产'
      }
    },
    {
      id: 'courtyard_villa_tech', era: 2, act: 2, name: '克里特柱廊庭院',
      prereqs: ['brick_housing', 'stone_aqueduct'], cost: { stone: 920, masonry: 40, fabric: 26, gold: 700, knowledge: 2100 },
      desc: '引入陶管给排水与克里特式彩绘柱廊中庭，将既有木石长屋原地升级为「柱廊庭院」（+5→+7 人）！',
      effectTag: '原地升级所有长屋 → T2 柱廊庭院（+7 人口/座）',
      goalHint: '研究「克里特柱廊庭院」原地升级全部长屋',
      ocean: {
        name: '深海拱顶暖流礁宅',
        desc: '引入暖流循环与玄武拱顶中厅，将既有珊瑚大穴原地升级为「拱顶礁宅」（+5→+7 人）！',
        effectTag: '原地升级所有大穴 → T2 拱顶礁宅（+7 人口/座）',
        goalHint: '研究「深海拱顶暖流礁宅」原地升级全部大穴'
      }
    },
    {
      id: 'civic_theatre', era: 2, act: 2, name: '迪奥尼索斯露天剧场',
      prereqs: ['city_charter', 'loom_weaving'], cost: { stone: 880, masonry: 38, fabric: 28, gold: 740, knowledge: 2200 },
      desc: '依山建起声学极佳的半圆形石阶剧场，将图腾广场升级为「露天剧场」并开启青铜理念分岔 ②！',
      effectTag: '原地升级图腾广场 → T2 露天剧场 · 开启青铜理念 ②',
      goalHint: '研究「迪奥尼索斯露天剧场」提振城邦士气',
      ocean: {
        name: '深海声波和鸣礼堂',
        desc: '将既有圣石礁台原地升级为「声波礼堂」，以深海声波共鸣提振士气并开启理念分岔 ②！',
        effectTag: '原地升级圣石礁台 → T2 声波礼堂 · 开启青铜理念 ②',
        goalHint: '研究「深海声波和鸣礼堂」提振礁邦士气'
      }
    },
    {
      id: 'diplomatic_envoys', era: 2, act: 2, name: '阿马尔奈外交信使',
      prereqs: ['river_wharf', 'bronze_levy'], cost: { fabric: 30, bronze: 38, gold: 820, knowledge: 2320 },
      desc: '建立以泥板国书通联列强的常驻信使制度，刺探省 20%、额外 +1 条商路且纳贡收益 +15%。',
      effectTag: '商路 +1 条 · 刺探省 20% · 纳贡 +15%',
      goalHint: '研究「阿马尔奈外交信使」拓展商贸与情报',
      ocean: {
        name: '暗流声纹外交信使',
        desc: '派驻深海声纹使团与暗流密探，刺探省 20%、额外 +1 条洋流商路且纳贡 +15%。',
        effectTag: '商路 +1 条 · 刺探省 20% · 纳贡 +15%',
        goalHint: '研究「暗流声纹外交信使」拓展商贸与情报'
      }
    },

    // Act 3 (12) —— 真实历史陨铁初探→鼓风提温→块炼海绵铁→折叠锻打排渣→赫梯渗碳淬火！
    {
      id: 'sun_cult', era: 2, act: 3, name: '卡尔纳克太阳神庙',
      prereqs: ['civic_theatre', 'masonry_engineering'], cost: { stone: 1080, masonry: 48, bronze: 44, gold: 980, knowledge: 2500 },
      desc: '竖立巍峨多柱大厅与方尖碑圣殿，以庄严国礼稳步提升全城邦全局产出与士气。',
      effectTag: '解锁祭司神庙（每座全局 +2% · 士气 +3%）',
      goalHint: '研究并兴建「祭司神庙」提升国运',
      ocean: {
        name: '深海潮汐圣殿礼制',
        desc: '兴建宏伟的深海潮汐圣殿，以庄严海礼稳步提升全礁邦全局产出与士气。',
        effectTag: '解锁潮汐圣殿（每座全局 +2% · 士气 +3%）',
        goalHint: '研究并兴建「潮汐圣殿」提升海国国运'
      }
    },
    {
      id: 'double_bellows', era: 2, act: 3, name: '双皮囊持续鼓风', fireRelated: true,
      prereqs: ['bronze_smelting', 'standard_weights'], cost: { lumber: 960, copper: 620, tin: 380, bronze: 50, gold: 960, knowledge: 2620 },
      desc: '为冶铸炉加装脚踏双皮囊交替送风，炉火连绵不绝，大幅提速冶铸并提高青铜转化率。',
      effectTag: '炉工冶铸速 +16% · 青铜转化 +6%',
      goalHint: '研究「双皮囊持续鼓风」加速青铜铸造并筹备高温冶炼',
      ocean: {
        name: '裂隙双腔持续增压',
        desc: '为深海铸室加装交替热泉增压腔，显著提速压铸并提升深海青铜转化率。',
        effectTag: '炉师压铸速 +16% · 深海青铜转化 +6%',
        goalHint: '研究「裂隙双腔持续增压」加速深海青铜铸造'
      }
    },
    {
      id: 'merchant_fleet', era: 2, act: 3, name: '腓尼基远航商路法',
      prereqs: ['river_wharf', 'diplomatic_envoys'], cost: { lumber: 1120, fabric: 42, bronze: 48, gold: 1160, knowledge: 2780 },
      desc: '制定跨海商站、护航与共同海损律例，大幅扩充被动商路运量并再增 1 条商路。',
      effectTag: '商路运量 +20% · 商路 +1 条',
      goalHint: '研究「腓尼基远航商路法」扩大被动商路收益',
      ocean: {
        name: '深海洋流远航商队法',
        desc: '制定深海洋流商站护航与分摊规约，大幅扩充洋流商路运量并再增 1 条商路。',
        effectTag: '洋流商路运量 +20% · 商路 +1 条',
        goalHint: '研究「深海洋流远航商队法」扩大被动商路收益'
      }
    },
    {
      id: 'phalanx_tactics', era: 2, act: 3, name: '霍普利特青铜方阵',
      prereqs: ['bronze_levy', 'double_bellows'], cost: { bronze: 62, fabric: 38, gold: 1220, knowledge: 2920 },
      desc: '整训圆盾相叠、长矛如林的重装步兵方阵，大幅提升常备军战力并压低伤损。',
      effectTag: '全军战力 +22% · 袭扰损失 -15%',
      goalHint: '研究「霍普利特青铜方阵」强化城邦军力',
      ocean: {
        name: '深海礁甲立体圆阵',
        desc: '整训立体协同的深海礁甲圆阵，大幅提升礁卫战力并压低海战伤损。',
        effectTag: '礁甲战力 +22% · 袭扰损失 -15%',
        goalHint: '研究「深海礁甲立体圆阵」强化礁邦军力'
      }
    },
    {
      id: 'codified_calendar', era: 2, act: 3, name: '巴比伦阴阳合历',
      prereqs: ['clay_tablets', 'sun_cult'], cost: { stone: 1200, masonry: 54, gold: 1280, knowledge: 3060 },
      desc: '推算置闰规律编纂精密阴阳合历，提升知识产出并减轻寒冬农产减益。',
      effectTag: '知识产出 +12% · 寒冬减产 -20%',
      goalHint: '研究「巴比伦阴阳合历」提速典籍与稳农时',
      ocean: {
        name: '深海大潮星汐总历',
        desc: '编纂精确的大潮汐与洋流矿汛总历，提升铭典产出并减轻寒流减益。',
        effectTag: '潮汐铭典 +12% · 寒流减产 -20%',
        goalHint: '研究「深海大潮星汐总历」提速铭典与稳藻汛'
      }
    },
    {
      id: 'metallurgy_casting', era: 2, act: 3, name: '商周失蜡精铸术', fireRelated: true,
      prereqs: ['double_bellows', 'codified_calendar'], cost: { copper: 800, tin: 500, bronze: 74, gold: 1480, knowledge: 3250 },
      desc: '以蜂蜡制模、外敷细泥脱蜡浇铸精巧礼器与机械构件，全面提升工具与青铜转化率。',
      effectTag: '全局成品转化 +6% · 青铜/工具 +10%',
      goalHint: '研究「商周失蜡精铸术」登峰青铜铸造技艺',
      ocean: {
        name: '深海高压精模铸造术',
        desc: '攻克深海复杂构件高压精模铸造工法，全面提升礁具与深海青铜转化率。',
        effectTag: '全局成品转化 +6% · 深海青铜/礁具 +10%',
        goalHint: '研究「深海高压精模铸造术」登峰青铜铸造技艺'
      }
    },
    {
      id: 'ziggurat_blueprint', era: 2, act: 3, name: '乌尔阶梯圣塔蓝图', optionalWonder: true,
      prereqs: ['sun_cult', 'courtyard_villa_tech'], cost: { stone: 1450, masonry: 75, bronze: 82, gold: 1680, knowledge: 3450 },
      desc: '筹建四阶可选青铜奇观「青铜太阳阶梯塔」（不卡时代晋升），与巨石星阵同城叠加永久祝福！',
      effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
      goalHint: '可选：研究「乌尔阶梯圣塔蓝图」修建青铜圣塔获取永久加成',
      ocean: {
        name: '深海青铜潮汐神殿蓝图',
        desc: '筹建四阶可选青铜奇观「深海青铜潮汐神殿」（不卡时代晋升），与巨碑叠加永久祝福！',
        effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
        goalHint: '可选：研究「深海青铜潮汐神殿蓝图」修建潮汐神殿获取永久加成'
      }
    },
    {
      id: 'meteoric_iron_study', era: 2, act: 3, name: '陨铁锤锻初探',
      prereqs: ['double_bellows', 'phalanx_tactics'], cost: { stone: 1380, copper: 780, bronze: 86, gold: 1850, knowledge: 3420 },
      desc: '【铁器探索 ①】收集坠落天铁试行锤锻匕首与刃器，首次惊觉这种暗银金属的硬度竟远超青铜！',
      effectTag: '全军战力 +8% · 金属采矿 +6% · 开启铁冶探索链',
      goalHint: '研究「陨铁锤锻初探」揭开铁器探索序幕',
      ocean: {
        name: '深海陨铁锤压初探',
        desc: '【深海铁器探索 ①】收集沉入海沟的铁镍陨核试行冷压制刃，惊觉其硬度远胜青铜！',
        effectTag: '礁甲战力 +8% · 深海采矿 +6% · 开启铁冶探索链',
        goalHint: '研究「深海陨铁锤压初探」揭开铁器探索序幕'
      }
    },
    {
      id: 'high_heat_trial', era: 2, act: 3, name: '木炭鼓风提温试炼', fireRelated: true,
      prereqs: ['metallurgy_casting', 'meteoric_iron_study'], cost: { stone: 1520, lumber: 1180, copper: 840, bronze: 98, gold: 2180, knowledge: 3620 },
      desc: '【铁器探索 ②】以致密硬木炭配双皮囊强力鼓风筑起竖炉，尝试将炉温推上千二百度还原赤铁矿！',
      effectTag: '全金属采矿 +12% · 炉工冶铸速 +8% · 逼近铁矿还原温区',
      goalHint: '研究「木炭鼓风提温试炼」攻克赤铁矿还原炉温',
      ocean: {
        name: '裂谷超热增压试炼',
        desc: '【深海铁器探索 ②】引聚更深层黑烟囱超热高压流体试炼裂谷铁砂，逼近固态还原阈值！',
        effectTag: '全深海采矿 +12% · 炉师压铸速 +8% · 逼近铁砂还原温区',
        goalHint: '研究「裂谷超热增压试炼」攻克铁砂还原阈值'
      }
    },
    {
      id: 'bloomery_sponge_iron', era: 2, act: 3, name: '块炼炉制取海绵铁', fireRelated: true,
      prereqs: ['high_heat_trial'], cost: { stone: 1750, masonry: 90, bronze: 120, gold: 2750, knowledge: 3920 },
      desc: '【铁器探索 ③】虽尚未达铁水熔点，但竖式块炼炉在固态还原下成功析出多孔夹渣的「海绵铁」铁块！',
      effectTag: '炉工冶铸速 +10% · 青铜/工具转化 +5% · 首次炼出海绵铁',
      goalHint: '研究「块炼炉制取海绵铁」攻克固态还原炼铁法',
      ocean: {
        name: '裂谷热腔析出海绵铁',
        desc: '【深海铁器探索 ③】在高压热泉还原腔中成功从裂谷铁砂中析出多孔夹渣的「海绵铁」矿团！',
        effectTag: '炉师压铸速 +10% · 深海青铜/礁具转化 +5% · 首次析出海绵铁',
        goalHint: '研究「裂谷热腔析出海绵铁」攻克固态还原炼铁法'
      }
    },
    {
      id: 'folded_forging_slag', era: 2, act: 3, name: '反复折叠锻打排渣', fireRelated: true,
      prereqs: ['bloomery_sponge_iron'], cost: { stone: 1980, masonry: 110, bronze: 142, fabric: 60, gold: 3350, knowledge: 4250 },
      desc: '【铁器探索 ④】将烧红的海绵铁置于铁砧反复折叠、重锤锻打挤出液态炉渣，终得致密坚韧的熟铁！',
      effectTag: '全军战力 +10% · 全局成品转化 +5% · 掌握锻打熟铁工艺',
      goalHint: '研究「反复折叠锻打排渣」将海绵铁锻打为坚韧熟铁',
      ocean: {
        name: '高压折叠锻压排渣',
        desc: '【深海铁器探索 ④】将热腔海绵铁在超压锻砧上反复折叠压挤排出矿渣，终得致密淬海熟铁！',
        effectTag: '礁甲战力 +10% · 全局成品转化 +5% · 掌握锻压熟铁工艺',
        goalHint: '研究「高压折叠锻压排渣」将海绵铁锻压为熟铁'
      }
    },
    {
      id: 'dawn_of_iron', era: 2, act: 3, name: '赫梯渗碳淬火 · 铁器时代黎明', fireRelated: true,
      prereqs: ['folded_forging_slag'],
      extraReq: { buildings: { smelter: 3 } },
      cost: { stone: 2300, masonry: 138, bronze: 175, fabric: 78, gold: 4050, knowledge: 4650 },
      desc: '【铁器探索 ⑤】效法赫梯工匠将锻打熟铁渗碳增硬并急水淬火，铁刃彻底超越青铜！城邦原地晋升为第 3 时代·铁器帝国（零清零）！',
      effectTag: '★ 原地晋升第 3 时代·铁器时代（全部建筑/人口/外交完整继承！）',
      goalHint: '拥有 3 座青铜铸坊后，研究「赫梯渗碳淬火 · 铁器时代黎明」晋升铁器时代！',
      ocean: {
        name: '裂谷渗碳淬火 · 深海铁器黎明',
        desc: '【深海铁器探索 ⑤】将锻压熟铁经热泉碳脉渗碳并急流冷淬，铁刃彻底超越青铜！礁邦原地晋升为第 3 时代·裂谷海国（零清零）！',
        effectTag: '★ 原地晋升第 3 时代·裂谷铁器时代（全部建筑/人口/外交完整继承！）',
        goalHint: '拥有 3 座青铜铸室后，研究「裂谷渗碳淬火 · 深海铁器黎明」晋升铁器时代！'
      }
    },

    // ==================== ERA 3 · 铁器时代（30 项） ====================
    // Act 1 (10)
    {
      id: 'bloomery_iron', era: 3, act: 1, name: '锻铁农具与铁砧', fireRelated: true,
      prereqs: ['dawn_of_iron'], cost: { stone: 1700, bronze: 75, gold: 2200, knowledge: 4500 },
      desc: '普及铁砧锻坊与规模化赤铁矿采掘，解锁铁矿、熟铁锭，工具原地进化为「精铁工具」！',
      effectTag: '解锁铁矿与熟铁锭 · 工具进化为精铁工具',
      goalHint: '研究「锻铁农具与铁砧」开启铁矿与熟铁量产',
      ocean: {
        name: '裂谷熟铁器具与铁砧',
        desc: '普及深海锻砧与黑烟囱铁砂规模采掘，解锁裂谷铁砂、淬海熟铁，器具进化为「精钢礁具」！',
        effectTag: '解锁裂谷铁砂与淬海熟铁 · 器具进化为精钢礁具',
        goalHint: '研究「裂谷熟铁器具与铁砧」开启铁砂与熟铁量产'
      }
    },
    {
      id: 'coal_prospecting', era: 3, act: 1, name: '深层煤炭勘探',
      prereqs: ['dawn_of_iron'], cost: { stone: 1750, lumber: 1320, gold: 2350, knowledge: 4650 },
      desc: '探明高热值深层石炭煤脉，解锁煤炭、煤矿竖井与煤矿工岗位！',
      effectTag: '解锁煤炭、煤矿竖井与煤矿工',
      goalHint: '研究「深层煤炭勘探」建立煤炭能源供应',
      ocean: {
        name: '裂谷热泉硫碳勘探',
        desc: '探明海底裂隙高能硫碳矿团，解锁热泉硫碳、硫碳井与硫碳矿员！',
        effectTag: '解锁热泉硫碳、硫碳井与硫碳矿员',
        goalHint: '研究「裂谷热泉硫碳勘探」建立深海能源供应'
      }
    },
    {
      id: 'deep_iron_mining', era: 3, act: 1, name: '阿基米德螺旋排水矿道',
      prereqs: ['bloomery_iron', 'coal_prospecting'], cost: { lumber: 1850, stone: 1950, iron: 30, gold: 2700, knowledge: 4950 },
      desc: '架设阿基米德螺旋提水器排干深井地下水，将铜锡双矿井原地升级为「深井金属矿」（铜+锡+铁）！',
      effectTag: '原地升级所有金属矿 → T3 深井金属矿（铜+锡+铁）',
      goalHint: '研究「阿基米德螺旋排水矿道」原地升级矿井产铁',
      ocean: {
        name: '螺旋排压深海裂谷矿道',
        desc: '架设螺旋排压井道深入裂谷，将海岭铜锡矿原地升级为「裂谷深井矿」（铜+锡+铁砂）！',
        effectTag: '原地升级所有金属矿 → T3 裂谷深井矿（铜+锡+铁砂）',
        goalHint: '研究「螺旋排压深海裂谷矿道」原地升级矿井产铁砂'
      }
    },
    {
      id: 'iron_plough', era: 3, act: 1, name: '三圃轮作与重型铁犁',
      prereqs: ['bloomery_iron'], cost: { food: 1950, lumber: 1620, iron: 26, gold: 2550, knowledge: 4800 },
      desc: '铸造带轮重型铁犁深翻黏土并推行三圃休耕轮作，将灌溉庄园原地升级为「铁犁大庄园」！',
      effectTag: '原地升级所有农田 → T3 铁犁大庄园',
      goalHint: '研究「三圃轮作与重型铁犁」原地升级庄园',
      ocean: {
        name: '深海三季轮作与重型铁耙',
        desc: '铸造熟铁深海耕耙并推行三季藻贝轮作，将梯级藻贝田原地升级为「深海轮作藻场」！',
        effectTag: '原地升级所有藻田 → T3 深海轮作藻场',
        goalHint: '研究「深海三季轮作与重型铁耙」原地升级藻场'
      }
    },
    {
      id: 'stone_townhouse_tech', era: 3, act: 1, name: '罗马连栋石砌民宅',
      prereqs: ['bloomery_iron'], cost: { stone: 2000, masonry: 56, iron: 28, gold: 2700, knowledge: 5050 },
      desc: '以熟铁锚件与石梁建成规整连栋多层民宅，将既有夯砖民居原地升级为「石砌民宅」（+3→+4 人）！',
      effectTag: '原地升级所有民居 → T3 石砌民宅（+4 人口/座）',
      goalHint: '研究「罗马连栋石砌民宅」原地升级全城民居',
      ocean: {
        name: '深海玄武连栋耐压礁居',
        desc: '普及熟铁铆接玄武拱顶，将既有珊瑚民居原地升级为「玄武礁居」（+3→+4 人）！',
        effectTag: '原地升级所有礁居 → T3 玄武礁居（+4 人口/座）',
        goalHint: '研究「深海玄武连栋耐压礁居」原地升级全海礁居'
      }
    },
    {
      id: 'blast_furnace_tech', era: 3, act: 1, name: '汉代水排双轴高炉', fireRelated: true,
      prereqs: ['deep_iron_mining', 'coal_prospecting'], cost: { stone: 2300, iron_ore: 720, coal: 440, iron: 40, gold: 3250, knowledge: 5350 },
      desc: '以水力曲柄水排驱动高炉持续鼓风，将青铜铸坊原地升级为「双轴鼓风高炉」并开启铁器理念 ①！',
      effectTag: '原地升级铸坊 → T3 双轴鼓风高炉 · 开启高炉双轴与理念 ①',
      goalHint: '研究「汉代水排双轴高炉」解锁双轴高炉核心！',
      ocean: {
        name: '深海潮驱双轴热泉高炉',
        desc: '以强潮轮驱增压热泉高炉，将深海青铜铸室原地升级为「双轴热泉高炉」并开启理念 ①！',
        effectTag: '原地升级铸室 → T3 双轴热泉高炉 · 开启双轴与理念 ①',
        goalHint: '研究「深海潮驱双轴热泉高炉」解锁热泉高炉核心！'
      }
    },
    {
      id: 'mint_reform', era: 3, act: 1, name: '银本位帝国铸币局',
      prereqs: ['bloomery_iron'], cost: { bronze: 75, iron: 32, gold: 3050, knowledge: 5200 },
      desc: '设立中央铸币局推行银本位标准钱币，将城邦金库原地升级为「帝国铸币厂」，税率上限 +5%！',
      effectTag: '原地升级金库 → T2 帝国铸币厂 · 税率上限 +5%',
      goalHint: '研究「银本位帝国铸币局」原地升级铸币厂',
      ocean: {
        name: '标准合金深海铭币署',
        desc: '统一深海合金铭币成色，将既有珠贝司库原地升级为「深海铭币署」，税率上限 +5%！',
        effectTag: '原地升级司库 → T2 深海铭币署 · 税率上限 +5%',
        goalHint: '研究「标准合金深海铭币署」原地升级铭币署'
      }
    },
    {
      id: 'pozzolan_cement', era: 3, act: 1, name: '罗马火山灰混凝土', fireRelated: true,
      prereqs: ['coal_prospecting', 'stone_townhouse_tech'], cost: { stone: 2450, coal: 460, masonry: 66, gold: 3450, knowledge: 5450 },
      desc: '将石灰与火山灰拌合浇筑水硬混凝土，将砖石货栈原地升级为「帝国大仓库」，砖石进化为「灰浆水泥」！',
      effectTag: '原地升级货栈 → T3 帝国大仓库 · 砖石进化为灰浆水泥',
      goalHint: '研究「罗马火山灰混凝土」进化水泥并大扩容',
      ocean: {
        name: '海底水硬火山灰水泥',
        desc: '研配海底火山灰水硬速凝浆料，将玄武货栈原地升级为「深海钢骨仓」，进化为「火山灰水泥」！',
        effectTag: '原地升级货栈 → T3 深海钢骨仓 · 进化为火山灰水泥',
        goalHint: '研究「海底水硬火山灰水泥」进化水泥并大扩容'
      }
    },
    {
      id: 'iron_silos', era: 3, act: 1, name: '钢箍密封防潮粮仓',
      prereqs: ['pozzolan_cement', 'iron_plough'], cost: { stone: 2380, iron: 40, masonry: 68, gold: 3550, knowledge: 5550 },
      desc: '用熟铁环箍与混凝土穹顶加固储粮仓，将砖砌大粮仓原地升级为「钢箍粮库」！',
      effectTag: '原地升级所有粮仓 → T3 钢箍粮库',
      goalHint: '研究「钢箍密封防潮粮仓」原地升级全部粮仓',
      ocean: {
        name: '钢骨密封承压保鲜仓',
        desc: '用合金钢肋与火山灰水泥加固冷仓，将承压保鲜仓原地升级为「钢骨保鲜仓」！',
        effectTag: '原地升级所有保鲜仓 → T3 钢骨保鲜仓',
        goalHint: '研究「钢骨密封承压保鲜仓」原地升级全部鲜仓'
      }
    },
    {
      id: 'provincial_governor', era: 3, act: 1, name: '波斯行省总督与御道',
      prereqs: ['mint_reform', 'stone_townhouse_tech'], cost: { masonry: 70, iron: 38, gold: 3850, knowledge: 5700 },
      desc: '效法波斯行省制与驿站御道统筹广袤疆域，解锁帝国级政体「帝国君主」与「匠师公会」！',
      effectTag: '解锁帝国君主与匠师公会政体',
      goalHint: '研究「波斯行省总督与御道」开启帝国级政体',
      ocean: {
        name: '海省总督与洋流干道',
        desc: '建立直属海省总督与洋流信标干道，解锁海国级政体「深海帝制」与「工匠商盟」！',
        effectTag: '解锁深海帝制与工匠商盟政体',
        goalHint: '研究「海省总督与洋流干道」开启海国级政体'
      }
    },

    // Act 2 (10)
    {
      id: 'steel_carburizing', era: 3, act: 2, name: '乌兹坩埚高碳钢', fireRelated: true,
      prereqs: ['blast_furnace_tech'], cost: { iron_ore: 1120, coal: 720, iron: 62, gold: 4400, knowledge: 5850 },
      desc: '【蒸汽工业探索 ①】在密闭耐火坩埚中精准渗碳熔炼高纯乌兹高碳钢，解锁双轴高炉「精钢冶炼模式」！',
      effectTag: '解锁精钢锭与双轴高炉精钢冶炼槽',
      goalHint: '研究「乌兹坩埚高碳钢」开启高炉精钢冶炼',
      ocean: {
        name: '热泉密封坩埚合金钢',
        desc: '【深海动力探索 ①】以高纯硫碳在密封高压热泉坩埚渗炼铁砂，解锁高炉「合金钢模式」与合金钢！',
        effectTag: '解锁深海合金钢与热泉高炉合金钢槽',
        goalHint: '研究「热泉密封坩埚合金钢」开启合金钢冶炼'
      }
    },
    {
      id: 'mechanical_power', era: 3, act: 2, name: '水轮凸轮机械传动',
      prereqs: ['steel_carburizing', 'iron_plough'], cost: { lumber: 2650, stone: 2550, iron: 68, steel: 240, gold: 5200, knowledge: 6150 },
      desc: '以水轮、凸轮与连杆将自然动能传往矿井工坊，解锁「水车磨坊」与「机械动力网格 (MW)」！',
      effectTag: '解锁水车磨坊与机械动力网格 (MW)',
      goalHint: '研究「水轮凸轮机械传动」开启机械动力网格',
      ocean: {
        name: '强潮涡轮凸轮传动',
        desc: '以耐蚀钢齿轮与凸轮传导深海强潮动能，解锁「潮汐轮机站」与「潮汐动力网格 (MW)」！',
        effectTag: '解锁潮汐轮机站与潮汐动力网格 (MW)',
        goalHint: '研究「强潮涡轮凸轮传动」开启潮汐动力网格'
      }
    },
    {
      id: 'glass_blowing', era: 3, act: 2, name: '叙利亚吹制光学玻璃', fireRelated: true,
      prereqs: ['coal_prospecting', 'pozzolan_cement'], cost: { stone: 2700, coal: 760, masonry: 80, gold: 4850, knowledge: 6000 },
      desc: '掌握长管吹制与高纯石英退火工艺，量产透光精镜，解锁「光学玻璃」与「玻璃工坊」！',
      effectTag: '解锁光学玻璃与玻璃工坊',
      goalHint: '研究「叙利亚吹制光学玻璃」量产光学玻璃',
      ocean: {
        name: '热泉压铸耐压光学晶镜',
        desc: '以热泉高温熔铸高纯矽砂，解锁「热泉晶镜」与「热泉晶镜室」！',
        effectTag: '解锁热泉晶镜与热泉晶镜室',
        goalHint: '研究「热泉压铸耐压光学晶镜」量产耐压晶镜'
      }
    },
    {
      id: 'iron_rebar', era: 3, act: 2, name: '《建筑十书》拱券大厦',
      prereqs: ['steel_carburizing', 'pozzolan_cement'], cost: { stone: 3000, masonry: 98, steel: 360, gold: 5900, knowledge: 6750 },
      desc: '集古典建筑力学大成，以精钢肋骨配混凝土筑起多层拱券大厦，柱廊庭院升级为「帝国公寓楼」(+10人)！',
      effectTag: '原地升级庭院 → T3 帝国公寓楼 (+10人) · 水泥省 10%',
      goalHint: '研究「《建筑十书》拱券大厦」原地升级公寓楼',
      ocean: {
        name: '深海钢骨拱券礁厦典范',
        desc: '将合金钢肋浇入火山灰水泥，将拱顶礁宅原地升级为「多层钢骨礁厦」（+7→+10 人）且水泥省 10%！',
        effectTag: '原地升级礁宅 → T3 多层钢骨礁厦 (+10人) · 水泥省 10%',
        goalHint: '研究「深海钢骨拱券礁厦典范」原地升级钢骨礁厦'
      }
    },
    {
      id: 'iron_infantry', era: 3, act: 2, name: '罗马百人队常备军团',
      prereqs: ['steel_carburizing', 'provincial_governor'], cost: { iron: 84, steel: 420, gold: 6450, knowledge: 6950 },
      desc: '编成纪律严明的钢甲常备军团，将石墙兵营升级为「铁甲要塞」并开启三大行省三路径整合！',
      effectTag: '原地升级兵营 → T3 铁甲要塞 · 开启三省整合与大一统',
      goalHint: '研究「罗马百人队常备军团」启动三省整合',
      ocean: {
        name: '深海钢甲常备卫团',
        desc: '将既有礁甲军营原地升级为「深海钢堡」，并开启周边三大海省「占领/归附/并购」三路径整合！',
        effectTag: '原地升级军营 → T3 深海钢堡 · 开启三海省整合与大一统',
        goalHint: '研究「深海钢甲常备卫团」启动三海省整合'
      }
    },
    {
      id: 'grand_harbor_tech', era: 3, act: 2, name: '亚历山大深水大港',
      prereqs: ['pozzolan_cement', 'mint_reform'], cost: { lumber: 2900, masonry: 92, iron: 72, fabric: 58, gold: 6100, knowledge: 6550 },
      desc: '以水硬混凝土筑成防波堤深水大港，将河港商栈升级为「帝国大港」，织物进化为「工业帆布」！',
      effectTag: '原地升级河港 → T2 帝国大港 · 织物进化为工业帆布',
      goalHint: '研究「亚历山大深水大港」升级商港与工业帆布',
      ocean: {
        name: '深海洋流枢纽总港',
        desc: '以火山灰水泥筑成洋流总港，将洋流商栈原地升级为「洋流总港」，藻锦进化为「钢丝藻网」！',
        effectTag: '原地升级商栈 → T2 洋流总港 · 进化为钢丝藻网',
        goalHint: '研究「深海洋流枢纽总港」升级总港与钢丝藻网'
      }
    },
    {
      id: 'imperial_exchange', era: 3, act: 2, name: '威尼斯复式记账交易所',
      prereqs: ['grand_harbor_tech', 'provincial_governor', 'steel_carburizing'], cost: { stone: 2950, masonry: 100, steel: 380, gold: 6950, knowledge: 7150 },
      desc: '引入借贷平衡复式账簿与大宗汇兑，将城邦集市原地升级为「帝国交易所」，贸易卖出价 +12%！',
      effectTag: '原地升级集市 → T3 帝国交易所 · 卖出收益 +12%',
      goalHint: '研究「威尼斯复式记账交易所」升级商业中枢',
      ocean: {
        name: '深海复式记账总商所',
        desc: '引入复式铭账与大宗海汇，将暖流易货广场原地升级为「深海总商所」，洋流卖出价 +12%！',
        effectTag: '原地升级广场 → T3 深海总商所 · 卖出收益 +12%',
        goalHint: '研究「深海复式记账总商所」升级深海商业中枢'
      }
    },
    {
      id: 'imperial_academy', era: 3, act: 2, name: '亚历山大博学学院',
      prereqs: ['glass_blowing', 'provincial_governor'], cost: { stone: 3250, masonry: 102, glass: 34, gold: 7200, knowledge: 6350 },
      desc: '汇聚天下学者建立博学学院与大书库，泥板书库升级为「帝国学院」（科限飙升）并开辟第 6 区！',
      effectTag: '原地升级书库 → T3 帝国学院 · 开辟第 6 区与铁器理念 ②',
      goalHint: '研究「亚历山大博学学院」开辟学院区并飙升科学上限！',
      ocean: {
        name: '深海博物总院',
        desc: '将既有潮汐铭典馆原地升级为「深海博物总院」（上限飙升），开辟第 6 场景区「博物院」与理念 ②！',
        effectTag: '原地升级铭典馆 → T3 深海博物总院 · 开辟第 6 区与理念 ②',
        goalHint: '研究「深海博物总院」开辟博物院区并飙升上限！'
      }
    },
    {
      id: 'optical_astronomy', era: 3, act: 2, name: '托勒密星盘与光学天文',
      prereqs: ['imperial_academy', 'glass_blowing', 'steel_carburizing'], cost: { steel: 720, glass: 68, masonry: 118, gold: 9600, knowledge: 12200 },
      desc: '精磨光学镜片并配齐黄铜星盘建造「观星天文台」，接入机械动力网格后极大拓宽科学上限！',
      effectTag: '解锁观星天文台（通电 +1650 科学上限/座）',
      goalHint: '研究并建造通电「观星天文台」突破科学上限',
      ocean: {
        name: '深海晶镜星潮测绘学',
        desc: '精磨深海耐压晶镜建造「晶镜观潮台」，接入潮汐动力网格后极大拓宽博物上限！',
        effectTag: '解锁晶镜观潮台（通电 +1650 博物上限/座）',
        goalHint: '研究并建造通电「晶镜观潮台」突破博物上限'
      }
    },
    {
      id: 'movable_type', era: 3, act: 2, name: '毕昇-古腾堡活字印刷术',
      prereqs: ['imperial_academy', 'steel_carburizing'], cost: { lumber: 3450, iron: 108, steel: 660, fabric: 82, gold: 9200, knowledge: 11600 },
      desc: '融合泥活字与金属活字压印机批量刊印典籍，解锁「活字印书坊」与帝国学院产生强劲交叉协同！',
      effectTag: '解锁活字印书坊（每座与帝国学院叠加协同科学！）',
      goalHint: '研究并建造「活字印书坊」激活学院协同',
      ocean: {
        name: '合金母模声纹铭印术',
        desc: '以合金声纹母模批量复制晶板典籍，解锁「声纹铭印厅」与博物总院产生交叉协同！',
        effectTag: '解锁声纹铭印厅（每座与博物总院叠加协同博物！）',
        goalHint: '研究并建造「声纹铭印厅」激活总院协同'
      }
    },

    // Act 3 (10) —— 真实历史达比焦炭炼铁→威尔金森精密镗床高压钢缸→纽科门泵→瓦特分离冷凝蒸汽机！
    {
      id: 'precision_machinery', era: 3, act: 3, name: '安提基特拉精密齿轮',
      prereqs: ['mechanical_power', 'steel_carburizing', 'glass_blowing'], cost: { iron: 132, steel: 1020, glass: 76, gold: 11200, knowledge: 14800 },
      desc: '精密铣削差动齿轮与传动轴承，将砖纺大工坊原地升级为「精密机械工坊」，每座轮机额外 +1 MW！',
      effectTag: '原地升级工坊 → T3 精密机械工坊 · 轮机 +1 MW/座',
      goalHint: '研究「安提基特拉精密齿轮」升级工坊并增动力',
      ocean: {
        name: '深海耐蚀精密齿轮组',
        desc: '将既有压砖工室原地升级为「深海精密工室」，并令每座潮汐轮机额外 +1 MW 动力！',
        effectTag: '原地升级工室 → T3 深海精密工室 · 轮机 +1 MW/座',
        goalHint: '研究「深海耐蚀精密齿轮组」升级工室并增动力'
      }
    },
    {
      id: 'civic_republic', era: 3, act: 3, name: '《十二铜表法》与元老院宪政',
      prereqs: ['imperial_academy', 'movable_type'], cost: { masonry: 138, fabric: 88, gold: 11800, knowledge: 15800 },
      desc: '公布成文公民法典与代议元老院宪政，解锁高科研高士气政体「共和议会」！',
      effectTag: '解锁「共和议会」政体（科学 +15% · 士气 +5%）',
      goalHint: '研究「《十二铜表法》与元老院宪政」解锁共和议会',
      ocean: {
        name: '《深海铭石法》与议会宪政',
        desc: '以铭石海宪与公开声纹议会汇聚民智，解锁高科研政体「深海共和议会」！',
        effectTag: '解锁「深海共和议会」政体（博物 +15% · 士气 +5%）',
        goalHint: '研究「《深海铭石法》与议会宪政」解锁海国共和政体'
      }
    },
    {
      id: 'coke_smelting', era: 3, act: 3, name: '达比焦炭炼铁与搅炼脱碳法', fireRelated: true,
      prereqs: ['steel_carburizing', 'precision_machinery'], cost: { iron_ore: 2350, coal: 1600, steel: 1450, gold: 12800, knowledge: 16800 },
      desc: '【蒸汽工业探索 ②】以干馏焦炭打破木炭瓶颈并结合搅炼炉脱碳除杂，高炉精钢 +18% 且煤耗 -15%！',
      effectTag: '高炉精钢产出 +18% · 煤耗 -15%',
      goalHint: '研究「达比焦炭炼铁与搅炼脱碳法」跃升炼钢效率',
      ocean: {
        name: '高纯硫碳精炼与搅炼脱杂法',
        desc: '【深海动力探索 ②】提纯高能硫碳并结合热泉搅炼脱杂，深海合金钢 +18% 且硫碳耗 -15%！',
        effectTag: '热泉高炉合金钢 +18% · 硫碳耗 -15%',
        goalHint: '研究「高纯硫碳精炼与搅炼脱杂法」跃升合金钢效率'
      }
    },
    {
      id: 'steel_logistics', era: 3, act: 3, name: '帝国驰道与铁甲后勤',
      prereqs: ['iron_infantry', 'grand_harbor_tech'], cost: { food: 3200, steel: 1320, fabric: 94, gold: 13000, knowledge: 17400 },
      desc: '铺筑条石帝国驰道与标准粮械转运站，全军战力 +20%，占领行省常备驻军需求减免 1 人！',
      effectTag: '全军战力 +20% · 占领行省驻军需求 -1',
      goalHint: '研究「帝国驰道与铁甲后勤」助力行省整合',
      ocean: {
        name: '洋流补给道与钢甲后勤',
        desc: '以标准洋流补给站与货舟保障前线，钢甲战力 +20%，占领海省常备驻军需求减免 1 人！',
        effectTag: '钢甲战力 +20% · 占领海省驻军需求 -1',
        goalHint: '研究「洋流补给道与钢甲后勤」助力海省整合'
      }
    },
    {
      id: 'continental_federation', era: 3, act: 3, name: '德洛斯-大陆联邦同盟',
      prereqs: ['civic_republic', 'iron_infantry'], cost: { masonry: 152, steel: 1680, glass: 96, gold: 14200, knowledge: 19200 },
      desc: '缔结诸省共治共荣的大陆联邦宪章，解锁终极政体「大陆联邦」，放大帝国大一统红利！',
      effectTag: '解锁「大陆联邦」政体（免行省维护 · 一统红利 +22%）',
      goalHint: '研究「德洛斯-大陆联邦同盟」解锁大陆联邦',
      ocean: {
        name: '深海诸省联邦同盟',
        desc: '缔结各海省共治的深海联邦宪章，解锁终极政体「深海诸省联邦」，放大深海大一统红利！',
        effectTag: '解锁「深海诸省联邦」政体（免海省维护 · 一统红利 +22%）',
        goalHint: '研究「深海诸省联邦同盟」解锁深海诸省联邦'
      }
    },
    {
      id: 'scientific_method', era: 3, act: 3, name: '培根实证科学方法',
      prereqs: ['optical_astronomy', 'movable_type'], cost: { steel: 1900, glass: 122, gold: 15400, knowledge: 20800 },
      desc: '确立受控实验、量化归纳与同行印证的现代科学方法，令学院×观星台×印书坊三重协同再升 +20%！',
      effectTag: '科学产出 +14% · 学院三重协同 +20%',
      goalHint: '研究「培根实证科学方法」爆发帝国科学',
      ocean: {
        name: '深海流体与光学实证科学',
        desc: '确立可重复验证的深海流体与光学实验法，令博物院×观潮台×铭印厅协同再升 +20%！',
        effectTag: '深海博物学 +14% · 博物三重协同 +20%',
        goalHint: '研究「深海流体与光学实证科学」爆发深海博物学'
      }
    },
    {
      id: 'iron_wonder_blueprint', era: 3, act: 3, name: '亚历山大灯塔总蓝图', optionalWonder: true,
      prereqs: ['scientific_method', 'iron_rebar'], cost: { masonry: 205, steel: 2300, glass: 140, gold: 16600, knowledge: 21800 },
      desc: '绘制四阶可选铁器奇观「星仪大图书馆与钢铁灯塔」总蓝图（不卡工业黎明），三代奇观同城共耀！',
      effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
      goalHint: '可选：研究「亚历山大灯塔总蓝图」兴建钢铁灯塔获取永久加成',
      ocean: {
        name: '裂谷钢骨观测穹顶蓝图',
        desc: '绘制四阶可选深海奇观「裂谷钢骨观测穹顶」总蓝图（不卡动力黎明），三代奇观同礁共耀！',
        effectTag: '可选奇观 · 永久全局加成（不卡时代晋升）',
        goalHint: '可选：研究「裂谷钢骨观测穹顶蓝图」兴建观测穹顶获取永久加成'
      }
    },
    {
      id: 'high_pressure_vessel', era: 3, act: 3, name: '威尔金森精密镗床与高压钢缸', fireRelated: true,
      prereqs: ['coke_smelting', 'precision_machinery'], cost: { iron: 185, steel: 3050, coal: 2050, gold: 17800, knowledge: 23000 },
      desc: '【蒸汽工业探索 ③】以炮筒精密镗床加工出严密不漏气的高压铁缸与活塞，彻底打通热机气密瓶颈！',
      effectTag: '熟铁/精钢产出 +8% · 开启大气蒸汽泵前提',
      goalHint: '研究「威尔金森精密镗床与高压钢缸」突破气密汽缸工艺',
      ocean: {
        name: '精密镗削与深海高压合金腔',
        desc: '【深海动力探索 ③】精密镗削严密耐压的合金钢压力腔与转子，打通超压涡轮气密瓶颈！',
        effectTag: '熟铁/合金钢产出 +8% · 开启压差涡轮前提',
        goalHint: '研究「精密镗削与深海高压合金腔」突破耐压舱壁工艺'
      }
    },
    {
      id: 'experimental_steam', era: 3, act: 3, name: '纽科门大气蒸汽泵试验', fireRelated: true,
      prereqs: ['high_pressure_vessel', 'scientific_method'], cost: { steel: 4200, glass: 158, coal: 2400, gold: 20500, knowledge: 25200 },
      desc: '【蒸汽工业探索 ④】建成首台以蒸汽冷凝形成真空、驱动摇臂抽水的纽科门大气蒸汽机，解锁「实验蒸汽锅炉」！',
      effectTag: '解锁「实验蒸汽锅炉」(+6 MW · 工业黎明必备)',
      goalHint: '研究并建造「实验蒸汽锅炉」筹备瓦特蒸汽机突破',
      ocean: {
        name: '热泉压差涡轮原型试验',
        desc: '【深海动力探索 ④】建成首台将热泉硫碳高压温差化作连续机械转矩的原型机，解锁「热泉超压涡轮」！',
        effectTag: '解锁「热泉超压涡轮」(+6 MW · 动力黎明必备)',
        goalHint: '研究并建造「热泉超压涡轮」筹备动力黎明突破'
      }
    },
    {
      id: 'dawn_of_steam', era: 3, act: 3, name: '瓦特分离冷凝蒸汽机 · 工业黎明', fireRelated: true,
      prereqs: ['experimental_steam', 'precision_machinery'],
      extraReq: { buildings: { steam_boiler: 1 } },
      cost: { masonry: 280, steel: 6800, glass: 205, coal: 2900, gold: 25500, knowledge: 27800 },
      desc: '【蒸汽工业探索 ⑤】加装分离冷凝器、飞球调速器与行星齿轮，将热效率成倍跃升并输出稳定旋转动力——工业纪元正式启幕！',
      effectTag: '★ 达成石器→青铜→铁器三时代大圆满 · 开启工业黎明盛典！',
      goalHint: '建成实验蒸汽锅炉后，研究「瓦特分离冷凝蒸汽机 · 工业黎明」迎来工业纪元！',
      ocean: {
        name: '双级循环热泉动力机 · 工业黎明',
        desc: '【深海动力探索 ⑤】加装双级冷凝循环腔、精密调速阀与行星齿轮，超压动力轰鸣响彻海渊——深海工业纪元启幕！',
        effectTag: '★ 达成石器→青铜→铁器三时代大圆满 · 开启深海工业盛典！',
        goalHint: '建成热泉超压涡轮后，研究「双级循环热泉动力机 · 工业黎明」迎来深海工业纪元！'
      }
    }
  ];

  // =========================================================================
  // 7. 三座可选永久四阶奇观大工程（不卡时代晋升 · 永久叠加全局祝福与天际线地标！）
  // =========================================================================
  const WONDERS = {
    stone: {
      id: 'stone', era: 1, unlockTech: 'megalith_plan',
      landName: '巨石星阵',
      oceanName: '潮汐玄武巨碑',
      landSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），4/4 落成后永久矗立聚落中轴。',
      oceanSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），4/4 落成后永久矗立礁心。',
      stages: [
        {
          stage: 1, name: '夯土奠基', oceanName: '礁盘筑基',
          desc: '平整中轴祭台基址并夯实深厚土石地基。',
          oceanDesc: '清理平坦礁坪并以玄武条石垒砌稳固基盘。',
          cost: { stone: 190, lumber: 150, tools: 5, fabric: 4 },
          rewardTag: '永久：士气上限 +4% · 石与木产 +8%',
          oceanRewardTag: '永久：士气上限 +4% · 礁石与巨藻 +8%'
        },
        {
          stage: 2, name: '竖立巨石柱', oceanName: '竖起玄武主碑',
          desc: '百人协作以滚木粗索竖起巨石柱环，铭刻氏族历代记忆。',
          oceanDesc: '借浮囊与海藻长索将玄武主碑立入基槽，镌刻潮汐记忆。',
          cost: { stone: 310, lumber: 210, masonry: 7, tools: 7, knowledge: 210 },
          rewardTag: '永久：知识产出 +12% · 知识上限 +120',
          oceanRewardTag: '永久：潮汐铭典 +12% · 铭典上限 +120'
        },
        {
          stage: 3, name: '架设星轨横梁', oceanName: '镶嵌潮汐铜环',
          desc: '按冬夏至星影精准架设巨石横梁，统筹四季农时。',
          oceanDesc: '按大潮周期精准镶嵌测量铜环，统筹洋流时令。',
          cost: { stone: 460, masonry: 11, copper: 110, fabric: 8, tools: 9, knowledge: 340 },
          rewardTag: '永久：全局产出 +4% · 成品转化 +6%',
          oceanRewardTag: '永久：全局产出 +4% · 成品转化 +6%'
        },
        {
          stage: 4, name: '铸嵌初铜圣徽 · 落成', oceanName: '点亮热泉铜核 · 落成',
          desc: '将闪耀赤铜铭纹嵌入星阵中轴，巨石星阵落成并永久护佑全文明！',
          oceanDesc: '将精炼赤铜核心嵌合热泉导管，潮汐巨碑璀璨落成并永久护佑全海国！',
          cost: { stone: 620, masonry: 14, copper: 165, tools: 12, knowledge: 460 },
          rewardTag: '永久：全局产出再 +4% · 巨石星阵落成永耀文明',
          oceanRewardTag: '永久：全局产出再 +4% · 潮汐巨碑落成永耀海国'
        }
      ]
    },
    bronze: {
      id: 'bronze', era: 2, unlockTech: 'ziggurat_blueprint',
      landName: '青铜太阳阶梯塔',
      oceanName: '深海青铜潮汐神殿',
      landSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），与巨石星阵同城辉映。',
      oceanSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），与潮汐巨碑同礁辉映。',
      stages: [
        {
          stage: 1, name: '夯石台基', oceanName: '玄武潮基',
          desc: '以巨型方石与砖灰夯筑宏阔台基，稳托整座城邦圣塔。',
          oceanDesc: '以互锁玄武巨块与矿灰筑牢深海神殿基盘。',
          cost: { stone: 1520, lumber: 1080, masonry: 108, gold: 1900 },
          rewardTag: '永久：士气上限 +4% · 砌材与石产 +8%',
          oceanRewardTag: '永久：士气上限 +4% · 玄武砖与礁石 +8%'
        },
        {
          stage: 2, name: '三层砖阶', oceanName: '三层潮阶',
          desc: '逐层砌起三层阶梯平台与商贸碑廊，吸引四方商旅云集。',
          oceanDesc: '逐层叠砌三层玄武潮汐圣阶与洋流信标廊。',
          cost: { stone: 2050, masonry: 168, bronze: 142, fabric: 84, gold: 3150, knowledge: 2950 },
          rewardTag: '永久：被动商路 +2 条 · 全邦税收 +10%',
          oceanRewardTag: '永久：被动商路 +2 条 · 全邦税收 +10%'
        },
        {
          stage: 3, name: '青铜回廊', oceanName: '深海青铜廊',
          desc: '以数百尊青铜巨柱环绕顶台并铭刻历法典籍。',
          oceanDesc: '以数百尊深海青铜巨柱环绕中殿并镌刻潮汐星典。',
          cost: { stone: 2650, masonry: 225, bronze: 218, fabric: 112, gold: 4550, knowledge: 4050 },
          rewardTag: '永久：知识产出 +10% · 青铜转化 +8% · 科限 +350',
          oceanRewardTag: '永久：潮汐铭典 +10% · 青铜转化 +8% · 限 +350'
        },
        {
          stage: 4, name: '镀金日轮顶殿 · 落成', oceanName: '辉光潮核圣殿 · 落成',
          desc: '将鎏金青铜日轮圣殿安放塔巅，青铜奇观永铸城邦荣光！',
          oceanDesc: '将辉光青铜潮核圣穹封顶合拢，深海青铜神殿璀璨落成！',
          cost: { stone: 3300, masonry: 290, bronze: 295, fabric: 152, gold: 6200, knowledge: 5350 },
          rewardTag: '永久：全局产出 +5% · 青铜圣塔落成永耀城邦',
          oceanRewardTag: '永久：全局产出 +5% · 潮汐神殿落成永耀海国'
        }
      ]
    },
    iron: {
      id: 'iron', era: 3, unlockTech: 'iron_wonder_blueprint',
      landName: '星仪大图书馆与钢铁灯塔',
      oceanName: '裂谷钢骨观测穹顶',
      landSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），三代奇观同城共耀！',
      oceanSubtitle: '可选奇观 · 永久全局加成（不卡时代晋升），三代奇观同礁共耀！',
      stages: [
        {
          stage: 1, name: '水泥巨基', oceanName: '玄武水泥基盘',
          desc: '以钢筋灰浆水泥浇筑深埋岩床的巨型基座，稳承万丈钢塔。',
          oceanDesc: '以钢骨火山灰水泥浇筑铆接裂谷岩床的圆形承压基盘。',
          cost: { stone: 3600, masonry: 380, iron: 360, gold: 12500 },
          rewardTag: '永久：全基础上限 +12% · 士气上限 +5%',
          oceanRewardTag: '永久：全基础上限 +12% · 士气上限 +5%'
        },
        {
          stage: 2, name: '拱券书库回廊', oceanName: '深海钢肋拱架',
          desc: '筑起三层水泥拱券大图书馆回廊，汇聚天下典籍与机械蓝图。',
          oceanDesc: '架起三层合金钢承压拱肋与深海博物铭廊。',
          cost: { masonry: 520, steel: 3200, glass: 260, gold: 18500, knowledge: 22500 },
          rewardTag: '永久：科学上限 +900 · 科学 +12% · 商路 +2 条',
          oceanRewardTag: '永久：博物上限 +900 · 博物 +12% · 商路 +2 条'
        },
        {
          stage: 3, name: '精钢星仪穹架', oceanName: '晶镜压力穹壁',
          desc: '用精钢桁架与复合光学玻璃合拢星仪穹顶，内置传动巨轮输送动力！',
          oceanDesc: '用合金钢桁架与厚壁耐压晶镜合拢深海观测穹壁，内置潮汐导轮！',
          cost: { masonry: 680, steel: 5400, glass: 380, gold: 24500, knowledge: 27500 },
          rewardTag: '永久：精钢/水泥/玻璃 +10% · 动力网格 +3 MW',
          oceanRewardTag: '永久：合金钢/水泥/晶镜 +10% · 潮汐动力 +3 MW'
        },
        {
          stage: 4, name: '镜光旋转灯塔 · 落成', oceanName: '热泉声呐光核 · 落成',
          desc: '在塔巅安装精钢齿轮驱动的多面旋转灯塔，光柱穿透百里照耀帝国天际线！',
          oceanDesc: '在穹顶中枢激活超导热泉声呐光核，辉光穿透海渊永耀深海帝国！',
          cost: { masonry: 880, steel: 8600, glass: 520, coal: 2800, gold: 29500, knowledge: 32000 },
          rewardTag: '永久：全局产出 +6% · 旋转灯塔光束照耀大陆',
          oceanRewardTag: '永久：全局产出 +6% · 超导声呐光核照耀海渊'
        }
      ]
    }
  };

  // =========================================================================
  // 8. 连贯政体体系（初期部族共治 → 青铜 4 政体 → 铁器 4 帝国政体）
  // =========================================================================
  const GOVERNMENTS = [
    {
      id: 'anarchy', era: 1, selectable: false, unlockTech: null,
      name: '部族长老共治', oceanName: '礁群长老共治',
      shortTag: '青铜人口 >16 渐生行政松弛', oceanShortTag: '青铜人口 >16 渐生行政松弛',
      pros: '无改制负担，适合石器聚落与城邦初立阶段。',
      cons: '步入青铜时代后人口超 16 每人 -0.4% 全局产出（最高 -14%），研究宪章立制即消。',
      oceanPros: '无改制负担，适合浅礁聚落与礁邦初立阶段。',
      oceanCons: '步入青铜时代后人口超 16 每人 -0.4% 全局产出（最高 -14%），研究宪章立制即消。'
    },
    // 青铜 4 政体 (unlockTech: city_charter)
    {
      id: 'autocracy', era: 2, selectable: true, unlockTech: 'city_charter',
      name: '王权专制', oceanName: '礁王专制',
      shortTag: '军力 +28% · 零厌战 / 士气 -4%', oceanShortTag: '军力 +28% · 零厌战 / 士气 -4%',
      pros: '全军战力 +28%，奇袭与围城征伐零厌战惩罚。',
      cons: '严苛军令令全局士气 -4%。',
      oceanPros: '礁甲军力 +28%，奇袭与围城征伐零厌战惩罚。',
      oceanCons: '严苛军令令全礁邦士气 -4%。'
    },
    {
      id: 'democracy', era: 2, selectable: true, unlockTech: 'city_charter',
      name: '公民议事', oceanName: '潮汐议事',
      shortTag: '剧场 +30% · 知识 +10% / 军力 -10%', oceanShortTag: '礼堂 +30% · 铭典 +10% / 军力 -10%',
      pros: '文化剧场士气效果 +30%，知识产出 +10%。',
      cons: '议事掣肘导致军力 -10%。',
      oceanPros: '声波礼堂士气效果 +30%，潮汐铭典产出 +10%。',
      oceanCons: '议事掣肘导致礁甲军力 -10%。'
    },
    {
      id: 'oligarchy', era: 2, selectable: true, unlockTech: 'city_charter',
      name: '商贾寡头', oceanName: '商盟寡头',
      shortTag: '税限 50% · 商贸 -16% / 知识 -8%', oceanShortTag: '税限 50% · 商贸 -16% / 铭典 -8%',
      pros: '高税士气惩罚 -40%，税率上限升至 50%，市场与商路采购优惠 +16%。',
      cons: '重利轻学导致知识产出 -8%。',
      oceanPros: '高税士气惩罚 -40%，税率上限升至 50%，洋流商贸采购优惠 +16%。',
      oceanCons: '重利轻学导致潮汐铭典产出 -8%。'
    },
    {
      id: 'theocracy', era: 2, selectable: true, unlockTech: 'city_charter',
      name: '神权祭司', oceanName: '潮汐祭司',
      shortTag: '神庙 ×2 · 奇观 -10% / 学者 -12%', oceanShortTag: '圣殿 ×2 · 奇观 -10% / 学者 -12%',
      pros: '祭司神庙全局加成翻倍，各时代奇观造价 -10%。',
      cons: '教义束缚导致学者知识产出 -12%。',
      oceanPros: '潮汐圣殿全局加成翻倍，各时代奇观造价 -10%。',
      oceanCons: '教义束缚导致铭典学者产出 -12%。'
    },
    // 铁器 4 帝国政体
    {
      id: 'empire_monarchy', era: 3, selectable: true, unlockTech: 'provincial_governor',
      name: '帝国君主', oceanName: '深海帝制',
      shortTag: '军力 +32% · 驻军 -1 · 零厌战 / 士气 -4%', oceanShortTag: '军力 +32% · 驻军 -1 · 零厌战 / 士气 -4%',
      pros: '全军战力 +32%，占领行省驻军需求 -1，出征零厌战。',
      cons: '集权高压导致士气 -4%、科学 -5%。',
      oceanPros: '钢甲军力 +32%，占领海省驻军需求 -1，出征零厌战。',
      oceanCons: '集权高压导致士气 -4%、深海博物学 -5%。'
    },
    {
      id: 'guild_commonwealth', era: 3, selectable: true, unlockTech: 'provincial_governor',
      name: '匠师公会', oceanName: '工匠商盟',
      shortTag: '成品 +8% · 税限 55% · 并购 -15% / 军力 -10%', oceanShortTag: '成品 +8% · 税限 55% · 并购 -15% / 军力 -10%',
      pros: '全手工/工业成品 +8%，税率上限 55% 且高税惩罚 -40%，采购优惠 +16%，并购行省省 15%。',
      cons: '重商轻武导致军力 -10%、科学 -5%。',
      oceanPros: '全深海成品 +8%，税率上限 55% 且高税惩罚 -40%，采购优惠 +16%，并购海省省 15%。',
      oceanCons: '重商轻武导致军力 -10%、深海博物学 -5%。'
    },
    {
      id: 'republic', era: 3, selectable: true, unlockTech: 'civic_republic',
      name: '共和议会', oceanName: '深海共和议会',
      shortTag: '科学 +15% · 士气 +5% / 军力 -10%', oceanShortTag: '博物 +15% · 士气 +5% / 军力 -10%',
      pros: '科学 +15%，士气 +5%/上限 +5%，高税惩罚 -25%，和平归附行省门槛放宽。',
      cons: '议会掣肘导致军力 -10%。',
      oceanPros: '深海博物学 +15%，士气 +5%/上限 +5%，高税惩罚 -25%，和平归附海省门槛放宽。',
      oceanCons: '议会掣肘导致钢甲军力 -10%。'
    },
    {
      id: 'federation', era: 3, selectable: true, unlockTech: 'continental_federation',
      name: '大陆联邦', oceanName: '深海诸省联邦',
      shortTag: '免行省维护 · 一统 +22% / 税收 -8%', oceanShortTag: '免海省维护 · 一统 +22% / 税收 -8%',
      pros: '免除并购维护税与归附士气压力，每整合一省 +4% 全局，帝国大一统红利升至 +22%！',
      cons: '地方留成使税收 -8%。',
      oceanPros: '免除并购维护税与归附士气压力，每整合一海省 +4% 全局，深海大一统红利升至 +22%！',
      oceanCons: '海省留成使税收 -8%。'
    }
  ];

  // =========================================================================
  // 9. 三大连贯周边领土（Era 2 邻邦外交/商盟/纳贡 → Era 3 行省三路径整合→大一统）
  // =========================================================================
  const NEIGHBORS = [
    {
      id: 'south_granary',
      era2Name: '河谷农邦', era2OceanName: '暖流藻邦',
      era3Name: '南谷粮仓省', era3OceanName: '暖流藻海省',
      specialty: '沃野粮仓 · 石料充沛', oceanSpecialty: '丰沛藻原 · 玄武充沛',
      milBronze: 40, milIron: 64,
      initRel: 58, initHstl: 40, initUnrest: 10,
      garrisonLock: 2,
      spyCostBronze: 110, spyCostIron: 150,
      allyCost: { gold: 420, fabric: 18 },
      raidLootBronze: { gold: 95, food: 150, copper: 40, tin: 20 },
      raidLootIron: { gold: 150, food: 220, stone: 135, iron_ore: 70 },
      tributeBronze: { gold: 0.90, food: 2.2, lumber: 1.0 },
      yieldIron: { food: 2.4, stone: 1.3, gold: 1.0 },
      annexReqMorale: 101, annexMaxHstl: 30,
      annexCost: { gold: 1500, masonry: 60 },
      purchaseGold: 3400
    },
    {
      id: 'north_iron',
      era2Name: '岭南锡矿邦', era2OceanName: '海岭锡礁邦',
      era3Name: '北境铁山省', era3OceanName: '黑烟囱矿省',
      specialty: '富矿山脉 · 军备强悍', oceanSpecialty: '富矿海岭 · 礁甲强悍',
      milBronze: 68, milIron: 88,
      initRel: 38, initHstl: 60, initUnrest: 12,
      garrisonLock: 2,
      spyCostBronze: 145, spyCostIron: 170,
      allyCost: { gold: 620, fabric: 26 },
      raidLootBronze: { gold: 120, copper: 70, tin: 58 },
      raidLootIron: { gold: 175, iron_ore: 135, coal: 75 },
      tributeBronze: { gold: 1.05, copper: 1.05, tin: 0.85 },
      yieldIron: { iron_ore: 1.6, coal: 0.95, gold: 1.1 },
      annexReqMorale: 104, annexMaxHstl: 26,
      annexCost: { gold: 1950, iron: 72 },
      purchaseGold: 4400
    },
    {
      id: 'east_trade',
      era2Name: '海湾商埠', era2OceanName: '洋流商盟',
      era3Name: '东海商贸省', era3OceanName: '洋流总商省',
      specialty: '通商巨港 · 金库丰盈', oceanSpecialty: '洋流枢纽 · 铭币丰盈',
      milBronze: 54, milIron: 106,
      initRel: 48, initHstl: 50, initUnrest: 10,
      garrisonLock: 3,
      spyCostBronze: 130, spyCostIron: 195,
      allyCost: { gold: 540, fabric: 22 },
      raidLootBronze: { gold: 195, copper: 48, tin: 38 },
      raidLootIron: { gold: 280, iron_ore: 88, coal: 58 },
      tributeBronze: { gold: 1.85, copper: 0.60, tin: 0.45 },
      yieldIron: { gold: 2.6, iron_ore: 0.7, coal: 0.55 },
      annexReqMorale: 107, annexMaxHstl: 22,
      annexCost: { gold: 2500, glass: 52 },
      purchaseGold: 5500
    }
  ];

  // =========================================================================
  // 10. 机械动力网格（4 大配电模块）、易物方案（8）与探路任务（3）
  // =========================================================================
  const POWER_MODULES = [
    {
      id: 'mines', mw: 2,
      name: '矿井机械传动', oceanName: '矿井潮汐传动',
      effect: '金属矿与煤炭产量 +18%', oceanEffect: '裂谷矿砂与硫碳产量 +18%'
    },
    {
      id: 'cement', mw: 2,
      name: '水泥机械搅炼', oceanName: '火山灰潮汐搅炼',
      effect: '砌材/灰浆水泥加工提速 +22%', oceanEffect: '火山灰水泥加工提速 +22%'
    },
    {
      id: 'craft', mw: 2,
      name: '精密工坊传动', oceanName: '精密工室潮汐传动',
      effect: '工匠与炉工成品加工提速 +18%', oceanEffect: '深海工匠与炉师加工提速 +18%'
    },
    {
      id: 'academy', mw: 3,
      name: '学院机械星仪', oceanName: '博物院潮汐星仪',
      effect: '观星台通电 (+1650 科限/座) · 科学 +15%（每台观星台 +1 MW）',
      oceanEffect: '观潮台通电 (+1650 博限/座) · 博物 +15%（每台观潮台 +1 MW）'
    }
  ];

  const BARTER_TRADES = [
    { id: 'food_to_lumber',    from: 'food',   fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'food_to_stone',     from: 'food',   fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_stone',   from: 'lumber', fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_furs',    from: 'lumber', fromAmt: 100, to: 'furs',      toAmt: 52 },
    { id: 'stone_to_lumber',   from: 'stone',  fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'stone_to_copper',   from: 'stone',  fromAmt: 120, to: 'copper',    toAmt: 55 },
    { id: 'furs_to_copper',    from: 'furs',   fromAmt: 80,  to: 'copper',    toAmt: 52 },
    { id: 'food_to_knowledge', from: 'food',   fromAmt: 150, to: 'knowledge', toAmt: 45 }
  ];

  const SCOUT_MISSIONS = [
    {
      id: 'forage', name: '近郊寻食', oceanName: '浅礁寻贝', minSoldiers: 1, baseDuration: 22,
      desc: '派卫兵沿周边巡查采收野果、猎物与零散建材。',
      oceanDesc: '派礁卫巡游浅礁坪，采收贝类、海鱼与漂浮巨藻。',
      rewards: { food: [50, 86], lumber: [28, 52] }
    },
    {
      id: 'hunt_furs', name: '远野狩猎', oceanName: '深沟围猎', minSoldiers: 2, baseDuration: 34,
      desc: '深入猎场围猎大兽，带回大批毛皮、食源与地形见闻。',
      oceanDesc: '深入海底海沟追猎大型海兽，带回海兽韧皮与海图见闻。',
      rewards: { food: [68, 115], furs: [30, 56], knowledge: [14, 24] }
    },
    {
      id: 'ore_survey', name: '矿崖勘探', oceanName: '热泉探矿', minSoldiers: 2, baseDuration: 42,
      desc: '踏勘远方岩崖与古迹，带回石料、知识与金属矿样本。',
      oceanDesc: '沿热泉裂隙与火山岩壁勘查，带回礁石、铭典与铜矿样本。',
      rewards: { stone: [68, 120], knowledge: [28, 48], copper: [20, 40] }
    }
  ];

  // =========================================================================
  // 11. 6 组跨时代永久互斥文明理念分岔（2 石器 + 2 青铜 + 2 铁器，全部永久保留！）
  // =========================================================================
  const DOCTRINES = [
    // Stone 1
    {
      id: 'stone_subsistence', era: 1, unlockTech: 'oral_tradition',
      title: '石器理念 ① · 生存之道', oceanTitle: '石器理念 ① · 深海生计',
      choices: [
        {
          id: 'nomad_hunt',
          name: '游猎尚武传统', oceanName: '海沟围猎传统',
          shortStat: '渔猎 +20% · 战力 +16% · 探路 +20%', oceanShortStat: '捕捞 +20% · 守礁 +16% · 探路 +20%',
          desc: '尊崇弓矛勇武与远野巡猎，族人矫健善战，猎获与毛皮丰盈（农产 -6%）。',
          oceanDesc: '尊崇骨矛围猎与海沟巡弋，族人矫健善战，海产与韧皮丰盈（藻田 -6%）。',
          effectTag: '渔猎 +20% · 毛皮 +15% · 全军战力 +16% · 探路提速 20%（农产 -6%）',
          oceanEffectTag: '深海捕捞 +20% · 韧皮 +15% · 礁甲战力 +16% · 探路提速 20%（藻田 -6%）'
        },
        {
          id: 'agrarian_settle',
          name: '农耕定居传统', oceanName: '礁坪耕藻传统',
          shortStat: '农产 +18% · 人口 +16% · 仓容 +10%', oceanShortStat: '藻田 +18% · 人口 +16% · 洞容 +10%',
          desc: '深耕沃土、修仓囤粮、安居定邑，全族繁衍兴旺且仓库殷实（战力 -6%）。',
          oceanDesc: '深耕潮汐礁坪、扩凿冷窖、安礁重居，全族繁衍兴旺且洞储殷实（战力 -6%）。',
          effectTag: '农田 +18% · 人口增长 +16% · 基础上限 +10%（军力 -6%）',
          oceanEffectTag: '藻贝田 +18% · 人口增长 +16% · 基础上限 +10%（军力 -6%）'
        }
      ]
    },
    // Stone 2
    {
      id: 'stone_ethos', era: 1, unlockTech: 'totem_rite',
      title: '石器理念 ② · 礼工之辩', oceanTitle: '石器理念 ② · 圣碑与礁工',
      choices: [
        {
          id: 'megalith_ritual',
          name: '巨石祭礼崇拜', oceanName: '潮汐圣碑崇拜',
          shortStat: '知识 +12% · 士气 +4% · 奇观 -8%', oceanShortStat: '铭典 +12% · 士气 +4% · 奇观 -8%',
          desc: '崇尚星历祭典与宏伟巨石圣坛，凝聚全族敬畏之心，学者辈出、奇观易成（工匠速 -6%）。',
          oceanDesc: '崇尚月潮圣律与宏伟玄武巨碑，凝聚全族敬畏之心，学者辈出、奇观易成（工匠速 -6%）。',
          effectTag: '知识 +12% · 士气 +4% · 士气上限 +3% · 奇观造价 -8%（工匠速 -6%）',
          oceanEffectTag: '潮汐铭典 +12% · 士气 +4% · 士气上限 +3% · 奇观造价 -8%（工匠速 -6%）'
        },
        {
          id: 'artisan_craft',
          name: '百工实用巧艺', oceanName: '礁坊百工巧艺',
          shortStat: '工匠 +18% · 造价 -4% · 采矿 +10%', oceanShortStat: '工匠 +18% · 造价 -4% · 采矿 +10%',
          desc: '崇尚精工实作与器物革新，建材省耗且采矿迅猛（祭典士气 -3%）。',
          oceanDesc: '崇尚玄武精工与热泉器物革新，营建省料且热泉采矿迅猛（庆典士气 -3%）。',
          effectTag: '工匠速度 +18% · 成品转化 +5% · 建筑造价 -4% · 采矿 +10%',
          oceanEffectTag: '工匠速度 +18% · 成品转化 +5% · 营建造价 -4% · 采矿 +10%'
        }
      ]
    },
    // Bronze 1
    {
      id: 'bronze_expansion', era: 2, unlockTech: 'city_charter',
      title: '青铜理念 ① · 拓业路线', oceanTitle: '青铜理念 ① · 礁邦拓业',
      choices: [
        {
          id: 'maritime_commerce',
          name: '海商重贸派', oceanName: '洋流重贸派',
          shortStat: '商路 +2 · 采购 -10% · 税收 +8%', oceanShortStat: '商路 +2 · 采购 -10% · 税收 +8%',
          desc: '倾力开辟河海商网，以黄金与商队称雄列邦（军力 -8%）。',
          oceanDesc: '倾力打通深海洋流干线，以珠贝与商舟纵横四海（军力 -8%）。',
          effectTag: '商路 +2 条 · 市场采购 -10% · 税收 +8%（军力 -8%）',
          oceanEffectTag: '洋流商路 +2 条 · 广场采购 -10% · 税收 +8%（军力 -8%）'
        },
        {
          id: 'frontier_hegemony',
          name: '陆疆拓土派', oceanName: '海岭拓疆派',
          shortStat: '军力 +18% · 采矿 +10% · 建造 -4%', oceanShortStat: '军力 +18% · 采矿 +10% · 建造 -4%',
          desc: '深耕边塞矿脉与常备军阵，以坚实城防与拓土立威（采购 +6%）。',
          oceanDesc: '深耕海岭裂谷矿带与重甲礁卫，以铜戟礁壁威慑四海（采购 +6%）。',
          effectTag: '全军战力 +18% · 矿石产出 +10% · 建造省 4%（采购 +6%）',
          oceanEffectTag: '礁甲战力 +18% · 矿砂产出 +10% · 营建省 4%（采购 +6%）'
        }
      ]
    },
    // Bronze 2
    {
      id: 'bronze_order', era: 2, unlockTech: 'civic_theatre',
      title: '青铜理念 ② · 治世理念', oceanTitle: '青铜理念 ② · 礁邦治世',
      choices: [
        {
          id: 'codified_law',
          name: '成文法典派', oceanName: '铭石法典派',
          shortStat: '重税罚 -20% · 知识 +10% · 成品 +5%', oceanShortStat: '重税罚 -20% · 铭典 +10% · 成品 +5%',
          desc: '以严明成文法度与统一度量治邦，书吏与工坊井然有序（士气 -2%）。',
          oceanDesc: '以严明玄武铭法统筹税账与工室，铭典与压铸并进（士气 -2%）。',
          effectTag: '高税士气罚 -20% · 知识 +10% · 成品转化 +5%（士气 -2%）',
          oceanEffectTag: '高税士气罚 -20% · 铭典 +10% · 成品转化 +5%（士气 -2%）'
        },
        {
          id: 'civic_rites',
          name: '礼乐教化派', oceanName: '声波礼乐派',
          shortStat: '士气 +5% · 上限 +4% · 奇观省 8%', oceanShortStat: '士气 +5% · 上限 +4% · 奇观省 8%',
          desc: '以剧场礼乐与神庙德化凝聚人心，齐心共筑奇观（税限 -5%）。',
          oceanDesc: '以深海和鸣礼堂与潮汐大典凝聚族群共鸣，齐心筑造奇观（税限 -5%）。',
          effectTag: '士气 +5% · 士气上限 +4% · 奇观造价 -8%（税限 -5%）',
          oceanEffectTag: '士气 +5% · 士气上限 +4% · 奇观造价 -8%（税限 -5%）'
        }
      ]
    },
    // Iron 1
    {
      id: 'iron_school', era: 3, unlockTech: 'blast_furnace_tech',
      title: '铁器理念 ① · 工艺学派', oceanTitle: '铁器理念 ① · 深海工艺',
      choices: [
        {
          id: 'heavy_machinery',
          name: '重工机械学派', oceanName: '深海重工涡轮派',
          shortStat: '铁煤 +10% · 动力 ×1.10 · 建造 -4%', oceanShortStat: '铁碳 +10% · 动力 ×1.10 · 建造 -4%',
          desc: '崇尚厚重钢骨与大型机械工程，强化深井采掘、机械动力与基建效率。',
          oceanDesc: '崇尚耐压钢骨与强劲潮汐涡轮，强化裂谷采掘、潮汐动力与海国基建。',
          effectTag: '铁矿/煤炭 +10% · 动力网格增益 ×1.10 · 建筑造价 -4%',
          oceanEffectTag: '铁砂/硫碳 +10% · 潮汐动力增益 ×1.10 · 海国建造 -4%'
        },
        {
          id: 'natural_optics',
          name: '博物光学学派', oceanName: '深海晶镜博物派',
          shortStat: '科学 +12% · 科限 +500 · 玻璃 +12%', oceanShortStat: '博物 +12% · 博限 +500 · 晶镜 +12%',
          desc: '倾力支持学院格物、光学镜片精磨与天象观测，拓宽科学视野。',
          oceanDesc: '倾力支持深海博物研习、耐压晶镜熔铸与声呐观测，拓宽博物视野。',
          effectTag: '科学 +12% · 科学上限 +500 · 光学玻璃成品 +12%',
          oceanEffectTag: '深海博物学 +12% · 博物上限 +500 · 热泉晶镜成品 +12%'
        }
      ]
    },
    // Iron 2
    {
      id: 'iron_empire', era: 3, unlockTech: 'imperial_academy',
      title: '铁器理念 ② · 疆域体制', oceanTitle: '铁器理念 ② · 深海疆域',
      choices: [
        {
          id: 'centralized_highways',
          name: '集权干道帝国', oceanName: '中央洋流集权制',
          shortStat: '税收 +12% · 军力 +18% · 守军 -8%', oceanShortStat: '税收 +12% · 军力 +18% · 守军 -8%',
          desc: '以直贯王都的主干大道与中央总署统御四方，充盈税收并震慑邻省。',
          oceanDesc: '以直贯帝都的主干洋流航道与中央总署统御四海，充盈铭税并震慑海省。',
          effectTag: '税收 +12% · 全军战力 +18% · 行省围城守军需求 -8%',
          oceanEffectTag: '海国税收 +12% · 钢甲战力 +18% · 海省围城守军需求 -8%'
        },
        {
          id: 'autonomous_provinces',
          name: '自治行省联盟', oceanName: '自治海省联盟',
          shortStat: '士气限 +4% · 商路 +2 · 归附并购 -10%', oceanShortStat: '士气限 +4% · 商路 +2 · 归附并购 -10%',
          desc: '赋予行省充分商贸与自治权，抬升士气上限并大幅放宽和平归附与并购条件。',
          oceanDesc: '赋予各海省充分洋流商贸与自治权，抬升士气上限并放宽和平归附与并购条件。',
          effectTag: '士气上限 +4% · 被动商路 +2 条 · 归附/并购 -10% 且门槛 -3%',
          oceanEffectTag: '士气上限 +4% · 被动商路 +2 条 · 归附/并购 -10% 且门槛 -3%'
        }
      ]
    }
  ];

  // =========================================================================
  // 12. 36 项时代筛选交互抉择事件（12 石器 + 12 青铜 + 12 铁器，陆海双套纯净文案）
  // =========================================================================
  const DILEMMA_EVENTS = [
    // ---------- Era 1 石器时代 12 项 ----------
    {
      id: 'st_wandering_kin', era: 1, minPop: 2,
      tag: '部落抉择', oceanTag: '海礁抉择',
      title: '迁徙散族来投', oceanTitle: '漂流散族来投',
      desc: '一支迷途的小股同族疲惫来到聚落边缘，恳求分些口粮与落脚之地。',
      oceanDesc: '一支在暗流中离散的小股同族游到礁坪边缘，恳求分些藻贝与避流礁穴。',
      choices: [
        { label: '慷慨接纳同族', oceanLabel: '敞开礁穴接纳', cost: { food: 28 }, hint: '若有空房 +1 人口，否则士气 +8%(60s) 与知识', oceanHint: '若有空穴 +1 人口，否则士气 +8%(60s) 与铭典', effects: { addPopOrBuff: true, moraleDelta: 8, moraleSec: 60, res: { knowledge: 16 } } },
        { label: '赠粮换取技艺', oceanLabel: '赠贝换取秘法', cost: { food: 18 }, hint: '获知识 +22（未解锁则获石/建材）', oceanHint: '获铭典 +22（未解锁则获礁石/巨藻）', effects: { res: { knowledge: 22 }, fallbackRes: { lumber: 24, stone: 20 } } },
        { label: '婉拒并紧守营地', oceanLabel: '婉拒并紧守礁坪', hint: '全产出 +5%（50秒）', oceanHint: '全产出 +5%（50秒）', effects: { buffs: { prod: 50 } } }
      ]
    },
    {
      id: 'st_amber_vein', era: 1, minPop: 2,
      tag: '矿藏奇遇', oceanTag: '深海奇遇',
      title: '异彩矿岩现世', oceanTitle: '荧光矿脉现世',
      desc: '族人在岩缝深处发现了一块温润透亮的天然矿晶，众人议论纷纷。',
      oceanDesc: '族人在玄武岩缝发现了一簇幽蓝发光的深海矿晶，礁群众人议论纷纷。',
      choices: [
        { label: '献予长老研习', oceanLabel: '献予长老观测', hint: '知识 +26，科研提速 60 秒', oceanHint: '潮汐铭典 +26，研习提速 60 秒', effects: { res: { knowledge: 26 }, fallbackRes: { food: 28, lumber: 24 }, buffs: { research: 60 } } },
        { label: '敲作精良利器', oceanLabel: '磨作锋利礁刃', hint: '石料 +48（解锁工坊再得 +3 工具）', oceanHint: '玄武礁石 +48（解锁礁坊再得 +3 礁具）', effects: { res: { stone: 48 }, fallbackRes: { lumber: 38 }, crafts: { tools: 3 } } },
        { label: '陈列聚落振奋人心', oceanLabel: '悬于礁心振奋人心', hint: '士气 +9%（70秒）', oceanHint: '士气 +9%（70秒）', effects: { moraleDelta: 9, moraleSec: 70 } }
      ]
    },
    {
      id: 'st_migrating_herd', era: 1, minPop: 3,
      tag: '野外良机', oceanTag: '洋流良机',
      title: '迁徙兽群过境', oceanTitle: '洄游鱼潮过境',
      desc: '大批迁徙鹿群沿河谷缓缓经过，是难得的大猎良机，但也需全族奔忙。',
      oceanDesc: '浩荡远洋洄游鱼群正沿洋流涌过礁湾，是难得的丰捞良机。',
      choices: [
        { label: '全力合围捕猎', oceanLabel: '全力张网围捞', hint: '粮食 +72、毛皮 +24；士气暂降 -4%(40s)', oceanHint: '藻贝 +72、韧皮 +24；士气暂降 -4%(40s)', effects: { res: { food: 72, furs: 24 }, moraleDelta: -4, moraleSec: 40 } },
        { label: '稳健截留边缘', oceanLabel: '稳健守流捕捞', hint: '粮食 +42、毛皮 +14，毫无损耗', oceanHint: '藻贝 +42、韧皮 +14，毫无损耗', effects: { res: { food: 42, furs: 14 } } },
        { label: '记下迁徙规律', oceanLabel: '记录洄游潮律', hint: '知识 +24，食源增产 70 秒', oceanHint: '铭典 +24，藻贝增产 70 秒', effects: { res: { knowledge: 24 }, fallbackRes: { food: 30 }, buffs: { harvest: 70 } } }
      ]
    },
    {
      id: 'st_storm_omen', era: 1, minPop: 3,
      tag: '季候征兆', oceanTag: '潮汐征兆',
      title: '天际彩晕异象', oceanTitle: '深海奇潮涡流',
      desc: '天际浮现罕见彩晕，老人们说这是季风骤变的前兆，族人心神微动。',
      oceanDesc: '海底涌起罕见发光涡流，观潮老者说这是洋流转向的前兆。',
      choices: [
        { label: '趁机加固储仓', oceanLabel: '趁机加固储洞', cost: { lumber: 34, stone: 24 }, hint: '粮食 +45，全产出 +6%(70s)', oceanHint: '藻贝 +45，全产出 +6%(70s)', effects: { res: { food: 45 }, buffs: { prod: 70 } } },
        { label: '举行欢聚祈安', oceanLabel: '举行暖流欢聚', cost: { food: 30 }, hint: '士气 +11%（75秒）', oceanHint: '士气 +11%（75秒）', effects: { moraleDelta: 11, moraleSec: 75 } },
        { label: '冷静观象记事', oceanLabel: '冷静观流刻石', hint: '知识 +28', oceanHint: '潮汐铭典 +28', effects: { res: { knowledge: 28 }, fallbackRes: { stone: 30 } } }
      ]
    },
    {
      id: 'st_master_knapper', era: 1, minPop: 4,
      tag: '匠艺突破', oceanTag: '礁艺突破',
      title: '巧手工匠顿悟', oceanTitle: '巧手礁匠顿悟',
      desc: '年轻族人摸索出更利落的打磨手法，能显著提速器作，需耗一批原料试制。',
      oceanDesc: '年轻族人摸索出更利落的黑曜贝刃打磨手法，需耗一批礁材试制。',
      choices: [
        { label: '拨料全力试制', oceanLabel: '拨礁材全力试制', cost: { lumber: 32, stone: 32 }, hint: '工坊提速 80 秒，若解锁工坊获 +4 工具', oceanHint: '礁坊提速 80 秒，若解锁礁坊获 +4 礁具', effects: { buffs: { craft: 80 }, crafts: { tools: 4 } } },
        { label: '广授手法于众', oceanLabel: '广授巧法于众', hint: '知识 +22，全产出 +5%(60s)', oceanHint: '铭典 +22，全产出 +5%(60s)', effects: { res: { knowledge: 22 }, fallbackRes: { food: 26 }, buffs: { prod: 60 } } },
        { label: '留存原料稳步推进', oceanLabel: '留存礁材稳步推进', hint: '建材 +35、石料 +35', oceanHint: '巨藻韧木 +35、玄武礁石 +35', effects: { res: { lumber: 35, stone: 35 } } }
      ]
    },
    {
      id: 'st_blight_scare', era: 1, minPop: 4,
      tag: '储藏考验', oceanTag: '保鲜考验',
      title: '储粮受潮隐患', oceanTitle: '储窖暖流渗入',
      desc: '连日湿气渗入储粮堆，若不及时翻整抢救，恐损及近期的存粮。',
      oceanDesc: '一股异常暖流渗入储鲜窖，若不及时疏导冷流，恐损及近期存货。',
      choices: [
        { label: '动员翻整护仓', oceanLabel: '疏导冷流护窖', cost: { lumber: 24 }, hint: '粮食 +32、抗腐 60 秒、士气 +5%(50s)', oceanHint: '藻贝 +32、保鲜 60 秒、士气 +5%(50s)', effects: { res: { food: 32 }, buffs: { silo: 60 }, moraleDelta: 5, moraleSec: 50 } },
        { label: '趁鲜分食庆餐', oceanLabel: '趁鲜分食庆宴', cost: { food: 22 }, hint: '士气 +10%（70秒）', oceanHint: '士气 +10%（70秒）', effects: { moraleDelta: 10, moraleSec: 70 } },
        { label: '挑拣耐储良种', oceanLabel: '挑拣耐温良藻', hint: '食源产出 +15%（80秒）', oceanHint: '藻贝产出 +15%（80秒）', effects: { buffs: { harvest: 80 } } }
      ]
    },
    {
      id: 'st_neighbor_traders', era: 1, minPop: 5,
      tag: '部族往来', oceanTag: '礁群往来',
      title: '远方行商偶遇', oceanTitle: '远礁行旅偶遇',
      desc: '一支背负石料与毛皮的友好氏族途经外围，愿以物资互通有无。',
      oceanDesc: '一支驮载礁石与韧皮的友好远礁旅队途经外围，愿以海产矿石互通有无。',
      choices: [
        { label: '以食换石与皮', oceanLabel: '以贝换礁与皮', cost: { food: 55 }, hint: '石料 +62、毛皮 +26', oceanHint: '玄武礁石 +62、海兽韧皮 +26', effects: { res: { stone: 62, furs: 26 }, fallbackRes: { lumber: 48 } } },
        { label: '以材换智与矿', oceanLabel: '以藻换典与矿', cost: { lumber: 55 }, hint: '知识 +36（解锁铜矿再获 +30 铜矿）', oceanHint: '铭典 +36（解锁热泉铜再获 +30 铜矿）', effects: { res: { knowledge: 36, copper: 30 }, fallbackRes: { stone: 50 } } },
        { label: '款待结为友邻', oceanLabel: '礼遇结为友礁', cost: { food: 30 }, hint: '士气 +8% 且全产出 +5%(70s)', oceanHint: '士气 +8% 且全产出 +5%(70s)', effects: { moraleDelta: 8, moraleSec: 70, buffs: { prod: 70 } } }
      ]
    },
    {
      id: 'st_ancient_fossil', era: 1, minPop: 4,
      tag: '考古发现', oceanTag: '深海遗迹',
      title: '远古巨兽遗骸', oceanTitle: '深沟巨兽化石',
      desc: '溪谷塌方露出一具史前巨兽的完整骨骸，坚硬如石且蕴含远古生命脉络。',
      oceanDesc: '海沟岩滑露出一具史前巨兽的完整骨骸，坚硬胜礁且蕴含深海记忆。',
      choices: [
        { label: '研读骨骼脉络', oceanLabel: '研读巨骸纹理', hint: '知识 +38', oceanHint: '潮汐铭典 +38', effects: { res: { knowledge: 38 }, fallbackRes: { stone: 45, food: 24 } } },
        { label: '拆取坚骨制具', oceanLabel: '拆取巨骨制器', hint: '石料 +54、毛皮 +18、+3 工具', oceanHint: '礁石 +54、韧皮 +18、+3 礁具', effects: { res: { stone: 54, furs: 18 }, crafts: { tools: 3 } } },
        { label: '立骨振奋族心', oceanLabel: '竖骸振奋礁心', hint: '士气 +9% 且军力演武 70 秒', oceanHint: '士气 +9% 且护礁演练 70 秒', effects: { moraleDelta: 9, moraleSec: 70, buffs: { drill: 70 } } }
      ]
    },
    {
      id: 'st_harvest_bumper', era: 1, minPop: 3,
      tag: '丰收喜讯', oceanTag: '丰汛喜讯',
      title: '水土丰沛吉年', oceanTitle: '丰沛暖流奇汛',
      desc: '今岁溪谷风调雨顺，食源长势格外喜人，部落商议如何善用丰收。',
      oceanDesc: '本季礁坪浮游极盛，巨藻与双壳贝长势喜人，族群商议如何善用丰汛。',
      choices: [
        { label: '尽数归仓备寒', oceanLabel: '尽数入窖备寒', hint: '粮食 +85', oceanHint: '藻贝粮产 +85', effects: { res: { food: 85 } } },
        { label: '摆宴犒劳百工', oceanLabel: '设宴犒劳礁众', hint: '粮食 +28，士气 +10%(75s)', oceanHint: '藻贝 +28，士气 +10%(75s)', effects: { res: { food: 28 }, moraleDelta: 10, moraleSec: 75 } },
        { label: '选育良种传世', oceanLabel: '选育良藻传世', hint: '知识 +20，食源 +15%(85s)', oceanHint: '铭典 +20，藻贝 +15%(85s)', effects: { res: { knowledge: 20 }, buffs: { harvest: 85 } } }
      ]
    },
    {
      id: 'st_rival_scouts', era: 1, minPop: 5,
      tag: '边境讯息', oceanTag: '外海讯息',
      title: '陌路探子现踪', oceanTitle: '陌路游骑现踪',
      desc: '外围发现了陌生氏族留下的路标与行迹，不知来意是友是敌。',
      oceanDesc: '外围海沟发现了陌生氏族留下的珊瑚路标与游痕，不知来意是友是敌。',
      choices: [
        { label: '主动馈赠示好', oceanLabel: '主动赠贝示好', cost: { food: 40 }, hint: '知识 +32、建材 +45', oceanHint: '铭典 +32、巨藻韧木 +45', effects: { res: { knowledge: 32, lumber: 45 } } },
        { label: '严阵设防戒备', oceanLabel: '严阵布礁戒备', cost: { lumber: 34 }, hint: '士气 +7%(80s)、毛皮 +24', oceanHint: '士气 +7%(80s)、韧皮 +24', effects: { res: { furs: 24 }, fallbackRes: { food: 32 }, moraleDelta: 7, moraleSec: 80 } },
        { label: '暗中追踪踏勘', oceanLabel: '暗中尾随踏勘', hint: '石料 +48、知识 +18', oceanHint: '礁石 +48、铭典 +18', effects: { res: { stone: 48, knowledge: 18 } } }
      ]
    },
    {
      id: 'st_elder_debate', era: 1, minPop: 6,
      tag: '部族议事', oceanTag: '礁台议事',
      title: '长老革新之争', oceanTitle: '观潮长老革新之争',
      desc: '两位长老就“严守古法稳产”还是“放手试制新器”争执不下，请你拍板。',
      oceanDesc: '两位观潮长老就“严守古潮稳产”还是“放手试制新器”争执不下。',
      choices: [
        { label: '支持匠作革新', oceanLabel: '支持礁艺革新', cost: { food: 35 }, hint: '知识 +44，工坊提速 85 秒', oceanHint: '铭典 +44，礁坊提速 85 秒', effects: { res: { knowledge: 44 }, buffs: { craft: 85 } } },
        { label: '支持稳固食本', oceanLabel: '支持稳固藻本', hint: '食源增产 85 秒、士气 +5%(80s)', oceanHint: '藻贝增产 85 秒、士气 +5%(80s)', effects: { buffs: { harvest: 85 }, moraleDelta: 5, moraleSec: 80 } },
        { label: '折中兼收并蓄', oceanLabel: '折中兼采众长', hint: '全局产出 +6%（75秒）', oceanHint: '全局产出 +6%（75秒）', effects: { buffs: { prod: 75 } } }
      ]
    },
    {
      id: 'st_copper_meteor', era: 1, minPop: 6,
      tag: '金属曙光', oceanTag: '热泉奇矿',
      title: '天降赤矿奇石', oceanTitle: '裂隙涌出赤铜块',
      desc: '一块泛着暗红金属光泽的奇异矿石滚落山麓，锤击竟能延展变形！',
      oceanDesc: '海底热泉强喷涌出数块泛着赤红光泽的天然纯铜团块，敲击竟能延展变形！',
      choices: [
        { label: '敲研赤矿奥秘', oceanLabel: '测研赤铜奥秘', hint: '解锁铜矿获 +50 铜与 +34 知识，否则获石与知识', oceanHint: '解锁热泉铜获 +50 铜与 +34 铭典，否则获礁石与铭典', effects: { res: { copper: 50, knowledge: 34 }, fallbackRes: { stone: 72, knowledge: 34 } } },
        { label: '精制成批器坯', oceanLabel: '锻压成批器坯', hint: '获砌材 +5、工具 +4（未解锁则获材石）', oceanHint: '获石坯 +5、礁具 +4（未解锁则获藻礁）', effects: { crafts: { masonry: 5, tools: 4 }, fallbackRes: { lumber: 52, stone: 58 } } },
        { label: '展示全族鼓舞志气', oceanLabel: '巡展全礁鼓舞志气', hint: '士气 +11% 且全产出 +6%(75s)', oceanHint: '士气 +11% 且全产出 +6%(75s)', effects: { moraleDelta: 11, moraleSec: 75, buffs: { prod: 75 } } }
      ]
    },

    // ---------- Era 2 青铜时代 12 项 ----------
    {
      id: 'br_tin_caravan', era: 2,
      tag: '远方商队', oceanTag: '洋流商队',
      title: '外邦锡矿商队抵境', oceanTitle: '远洋锡砂商舟抵礁',
      desc: '一支远道而来的异邦商队携带着稀缺锡矿与精纺布匹停驻关外，愿与本邦交易。',
      oceanDesc: '一支远道而来的洋流商舟携带着海岭锡砂与深海锦帛停泊港外。',
      choices: [
        { label: '重金收购锡矿', oceanLabel: '珠贝收购锡砂', cost: { gold: 120 }, hint: '立即获锡矿 +90、铜矿 +65', oceanHint: '立即获海岭锡砂 +90、热泉铜 +65', effects: { res: { tin: 90, copper: 65 } } },
        { label: '按律征收关市税', oceanLabel: '按律征收洋流关税', hint: '国库增收 +160 金币', oceanHint: '国库增收 +160 珠贝', effects: { res: { gold: 160 } } },
        { label: '款待商队打探海路', oceanLabel: '款待商舟打探航道', cost: { food: 95 }, hint: '获知识 +130 且士气 +6%(50s)', oceanHint: '获铭典 +130 且士气 +6%(50s)', effects: { res: { knowledge: 130 }, moraleDelta: 6, moraleSec: 50 } }
      ]
    },
    {
      id: 'br_foundry_breakthrough', era: 2, reqTech: 'bronze_smelting',
      tag: '冶金喜讯', oceanTag: '铸室喜讯',
      title: '青铜铸师改良配比', oceanTitle: '合金铸师改良配比',
      desc: '铸坊首领在高温浇注时发现更稳妥的铜锡配比，成品光洁坚韧，请示推广方式。',
      oceanDesc: '铸室首领在热泉压铸时发现更稳妥的铜锡比例，耐蚀度大幅提升。',
      choices: [
        { label: '拨矿试铸首批新锭', oceanLabel: '拨砂试铸首批新锭', cost: { copper: 80, tin: 45 }, hint: '获青铜锭 +12 且炉工提速 60 秒', oceanHint: '获深海青铜 +12 且炉师提速 60 秒', effects: { crafts: { bronze: 12 }, buffs: { furnace: 60 } } },
        { label: '铭刻配方归档书库', oceanLabel: '铭刻配方归档铭典', hint: '获知识 +155', oceanHint: '获潮汐铭典 +155', effects: { res: { knowledge: 155 } } },
        { label: '嘉奖工匠振奋城邦', oceanLabel: '嘉奖铸师振奋礁邦', hint: '士气 +8%(60s) 且工坊提速 50 秒', oceanHint: '士气 +8%(60s) 且工室提速 50 秒', effects: { moraleDelta: 8, moraleSec: 60, buffs: { craft: 50 } } }
      ]
    },
    {
      id: 'br_tax_dispute', era: 2, reqTech: 'coinage',
      tag: '城邦税政', oceanTag: '礁邦税政',
      title: '市集商贾请愿减税', oceanTitle: '广场海商请愿减税',
      desc: '集市各行商代表汇聚王庭阶下，恳请减免一季摊位税以促商旅兴旺。',
      oceanDesc: '暖流广场海商代表汇聚礁庭之外，恳请减免一季泊位税以促商流兴旺。',
      choices: [
        { label: '准予减免兴商安民', oceanLabel: '准予减免兴商安礁', cost: { gold: 90 }, hint: '士气 +9%(60s) 且全产出 +6%(55s)', oceanHint: '士气 +9%(60s) 且全产出 +6%(55s)', effects: { moraleDelta: 9, moraleSec: 60, buffs: { prod: 55 } } },
        { label: '严征商税充实国库', oceanLabel: '严征泊税充实国库', hint: '金币 +210，士气暂降 -5%(35s)', oceanHint: '珠贝 +210，士气暂降 -5%(35s)', effects: { res: { gold: 210 }, moraleDelta: -5, moraleSec: 35 } },
        { label: '改以清丈衡器调解', oceanLabel: '改以校准衡器调解', hint: '知识 +115、金币 +75', oceanHint: '铭典 +115、珠贝 +75', effects: { res: { knowledge: 115, gold: 75 } } }
      ]
    },
    {
      id: 'br_flood_silt', era: 2,
      tag: '河谷汛情', oceanTag: '暖流奇汛',
      title: '河谷丰汛沃泥冲积', oceanTitle: '深海暖流肥矿沉降',
      desc: '上游丰水顺渠涌入良田，留下厚厚一层黑亮肥泥，庄园有望迎来大丰收。',
      oceanDesc: '强暖流带来丰沛矿质沉降潮汐藻庄，藻贝有望迎来特大丰汛。',
      choices: [
        { label: '趁机清淤抢种增收', oceanLabel: '趁机导流扩培藻苗', hint: '粮食 +180 且食源增产 70 秒', oceanHint: '藻贝 +180 且藻贝增产 70 秒', effects: { res: { food: 180 }, buffs: { harvest: 70 } } },
        { label: '采收肥泥塑制砖坯', oceanLabel: '采收矿泥压制玄武砖', hint: '石料 +140、烧制砖石 +8', oceanHint: '玄武礁石 +140、玄武砖 +8', effects: { res: { stone: 140 }, crafts: { masonry: 8 } } }
      ]
    },
    {
      id: 'br_diplomat_gift', era: 2, reqTech: 'bronze_levy',
      tag: '列邦外交', oceanTag: '礁邦外交',
      title: '邻邦使节携礼来访', oceanTitle: '外海使团携礼来访',
      desc: '邻邦遣使前来探望，献上铜礼器并试探本邦虚实，如何应答颇具玄机。',
      oceanDesc: '邻礁遣使前来探望，献上青铜潮礼并试探本礁虚实。',
      choices: [
        { label: '厚礼回赠广结善缘', oceanLabel: '厚礼回赠广结海缘', cost: { gold: 130 }, hint: '全体邻邦关系 +12，士气 +6%(45s)', oceanHint: '全体邻礁关系 +12，士气 +6%(45s)', effects: { relAll: 12, moraleDelta: 6, moraleSec: 45 } },
        { label: '设宴套取邻邦情报', oceanLabel: '设宴打探邻礁虚实', hint: '全体邻邦情报 +1 且获知识 +130', oceanHint: '全体邻礁情报 +1 且获铭典 +130', effects: { intelAll: 1, res: { knowledge: 130 } } },
        { label: '阅兵示威彰显军容', oceanLabel: '礁卫列阵彰显海威', hint: '全军战力 +14%(60s)', oceanHint: '礁甲战力 +14%(60s)', effects: { buffs: { drill: 60 } } }
      ]
    },
    {
      id: 'br_scribe_archive', era: 2, reqTech: 'clay_tablets',
      tag: '典籍盛事', oceanTag: '铭典盛事',
      title: '泥板书库编纂大典', oceanTitle: '铭典馆编纂潮汐大典',
      desc: '书吏们将历代税册、星历与冶铸图谱整理成帙，呈请王庭裁定资助方案。',
      oceanDesc: '铭典学者将历代账册、潮历与压铸图谱刻成巨匣，呈请裁定资助方案。',
      choices: [
        { label: '拨款扩充书库典藏', oceanLabel: '拨款扩充铭典馆藏', cost: { gold: 110 }, hint: '知识 +210 且科研提速 60 秒', oceanHint: '铭典 +210 且研习提速 60 秒', effects: { res: { knowledge: 210 }, buffs: { research: 60 } } },
        { label: '颁布公开法典安民', oceanLabel: '铭石公开法典安礁', hint: '士气 +8%(60s)、知识 +90', oceanHint: '士气 +8%(60s)、铭典 +90', effects: { moraleDelta: 8, moraleSec: 60, res: { knowledge: 90 } } }
      ]
    },
    {
      id: 'br_theatre_premiere', era: 2, reqTech: 'civic_theatre',
      tag: '礼乐盛典', oceanTag: '和鸣盛典',
      title: '史诗新剧首演全邦', oceanTitle: '深海史诗和鸣首演',
      desc: '乐师谱写出歌颂先祖跨越石器迈向青铜的宏大史诗，全城翘首以待。',
      oceanDesc: '声波乐师谱写出歌颂先祖跨越浅礁迈向青铜的宏大和鸣，全礁翘首以待。',
      choices: [
        { label: '公费举办盛大庆典', oceanLabel: '公费举办全礁和鸣祭', cost: { food: 110, gold: 80 }, hint: '开启 45 秒全城盛典（士气 +14% · 上限 +8%）', oceanHint: '开启 45 秒全礁欢庆（士气 +14% · 上限 +8%）', effects: { buffs: { festival: 45 } } },
        { label: '向商旅售票充盈国库', oceanLabel: '向海商售席充盈国库', hint: '金币 +190、士气 +5%(40s)', oceanHint: '珠贝 +190、士气 +5%(40s)', effects: { res: { gold: 190 }, moraleDelta: 5, moraleSec: 40 } }
      ]
    },
    {
      id: 'br_wharf_boom', era: 2, reqTech: 'river_wharf',
      tag: '商港繁荣', oceanTag: '洋流商汛',
      title: '河港商船云集泊满', oceanTitle: '洋流商舟云集泊满',
      desc: '丰水季航运畅通，大批装载建材与铜锡的商船在河港排队等候卸货。',
      oceanDesc: '顺流季航道畅通，大批满载礁材与矿砂的深海商舟在商栈等候卸货。',
      choices: [
        { label: '加派人手抢卸紧缺矿', oceanLabel: '加派人手抢卸矿砂', hint: '铜矿 +95、锡矿 +65、金币 +110', oceanHint: '热泉铜 +95、锡砂 +65、珠贝 +110', effects: { res: { copper: 95, tin: 65, gold: 110 } } },
        { label: '统一加收港口泊费', oceanLabel: '统一加收商栈泊费', hint: '金币 +240', oceanHint: '珠贝 +240', effects: { res: { gold: 240 } } },
        { label: '免税换取远方海图', oceanLabel: '免税换取深渊海图', hint: '知识 +175 且商贸欢欣士气 +6%(45s)', oceanHint: '铭典 +175 且商贸欢欣士气 +6%(45s)', effects: { res: { knowledge: 175 }, moraleDelta: 6, moraleSec: 45 } }
      ]
    },
    {
      id: 'br_temple_oracle', era: 2, reqTech: 'sun_cult',
      tag: '圣殿吉兆', oceanTag: '潮殿吉兆',
      title: '祭司神庙日蚀吉兆', oceanTitle: '潮汐圣殿大潮奇象',
      desc: '正午天色微暗而日轮生晕，祭司宣称这是太阳神护佑城邦基业的大吉之兆。',
      oceanDesc: '百年一遇的共鸣大潮掠过圣殿柱廊，祭司宣称这是深海护佑礁邦的吉兆。',
      choices: [
        { label: '顺势祭告凝聚民心', oceanLabel: '顺势大祭凝聚礁心', hint: '士气 +10%(65s) 且全产出 +6%(60s)', oceanHint: '士气 +10%(65s) 且全产出 +6%(60s)', effects: { moraleDelta: 10, moraleSec: 65, buffs: { prod: 60 } } },
        { label: '命学者精密测定历象', oceanLabel: '命学者精密测定潮律', hint: '知识 +210', oceanHint: '潮汐铭典 +210', effects: { res: { knowledge: 210 } } }
      ]
    },
    {
      id: 'br_artisan_guild', era: 2,
      tag: '百工行会', oceanTag: '深海工盟',
      title: '砖纺工匠请求立会', oceanTitle: '压砖藻锦工匠请立盟',
      desc: '各坊巧匠提议组建行业公会统一收徒传艺，以提高砖石与精纺织物成材率。',
      oceanDesc: '各工室巧匠提议组建深海工艺同盟统一传艺，提高玄武砖与藻锦成材率。',
      choices: [
        { label: '批准立会并赐启动金', oceanLabel: '批准立盟并赐启动金', cost: { gold: 100 }, hint: '工坊提速 75 秒，获砖石 +10、织物 +8', oceanHint: '工室提速 75 秒，获玄武砖 +10、藻锦 +8', effects: { buffs: { craft: 75 }, crafts: { masonry: 10, fabric: 8 } } },
        { label: '纳入官署统筹监管', oceanLabel: '纳入总署统筹监管', hint: '金币 +140、石料 +120', oceanHint: '珠贝 +140、玄武礁石 +120', effects: { res: { gold: 140, stone: 120 } } }
      ]
    },
    {
      id: 'br_border_skirmish', era: 2, reqTech: 'bronze_levy',
      tag: '边塞警讯', oceanTag: '海岭警讯',
      title: '矿堡外围零星冲突', oceanTitle: '海岭矿带零星冲突',
      desc: '数队来历不明的游兵在铜锡矿脉外围试探，矿工请求甲兵速往弹压。',
      oceanDesc: '数队来历不明的掠食游团在海岭铜锡矿外围试探，矿员请求礁卫弹压。',
      choices: [
        { label: '果断出击缴获矿车', oceanLabel: '果断出击缴获矿囊', hint: '铜矿 +95、锡矿 +55，军力演武 55 秒', oceanHint: '热泉铜 +95、锡砂 +55，礁卫演练 55 秒', effects: { res: { copper: 95, tin: 55 }, buffs: { drill: 55 } } },
        { label: '加固工事稳健守矿', oceanLabel: '加固礁壁稳健守矿', cost: { stone: 100 }, hint: '士气 +7%(55s)、金币 +120', oceanHint: '士气 +7%(55s)、珠贝 +120', effects: { moraleDelta: 7, moraleSec: 55, res: { gold: 120 } } }
      ]
    },
    {
      id: 'br_meteor_iron', era: 2,
      tag: '铁器先声', oceanTag: '裂谷先声',
      title: '天外陨铁震动铸坊', oceanTitle: '深渊陨铁矿核现世',
      desc: '一块异常坚硬的银灰金属坠落荒原，比青铜更利数分，引得铸师与学者惊叹不已。',
      oceanDesc: '一块异常坚硬的深灰金属块沉落裂谷边缘，比深海青铜更坚韧数分。',
      choices: [
        { label: '交由书库铸坊共研', oceanLabel: '交由铭典铸室共研', hint: '知识 +230、炉工提速 60 秒', oceanHint: '铭典 +230、炉师提速 60 秒', effects: { res: { knowledge: 230 }, buffs: { furnace: 60 } } },
        { label: '铸成礼器彰显威仪', oceanLabel: '铸成圣徽彰显威仪', hint: '士气 +10%(65s)、青铜锭 +10', oceanHint: '士气 +10%(65s)、深海青铜 +10', effects: { moraleDelta: 10, moraleSec: 65, crafts: { bronze: 10 } } }
      ]
    },

    // ---------- Era 3 铁器时代 12 项 ----------
    {
      id: 'ir_ore_vein', era: 3,
      tag: '矿脉奇遇', oceanTag: '裂谷矿遇',
      title: '深层赤铁富脉', oceanTitle: '裂谷深层富铁砂带',
      desc: '矿工在深井巷道尽头凿出一处闪耀光泽的富铁夹层，但上方岩壁略有松动。',
      oceanDesc: '矿员在深海裂谷岩隙探明一处致密富铁砂层，但周边岩壁压力偏高。',
      choices: [
        { label: '支护稳采富矿', oceanLabel: '承压稳采铁砂', hint: '铁矿 +140、石料 +110', oceanHint: '裂谷铁砂 +140、玄武礁石 +110', effects: { res: { iron_ore: 140, stone: 110 } } },
        { label: '连夜抢采深层脉', oceanLabel: '加压抢采全矿层', hint: '铁矿 +240、煤炭 +110；士气暂降 -4%(35s)', oceanHint: '铁砂 +240、硫碳 +110；士气暂降 -4%(35s)', effects: { res: { iron_ore: 240, coal: 110 }, moraleDelta: -4, moraleSec: 35 } },
        { label: '先令学者取样测绘', oceanLabel: '先令博物学者采样', hint: '科学 +240、铁矿 +65', oceanHint: '深海博物学 +240、铁砂 +65', effects: { res: { knowledge: 240, iron_ore: 65 } } }
      ]
    },
    {
      id: 'ir_furnace_slag', era: 3, reqTech: 'blast_furnace_tech',
      tag: '工业工艺', oceanTag: '热泉工艺',
      title: '高炉炉渣回用议案', oceanTitle: '热泉矿渣回用议案',
      desc: '炉工发现双轴高炉排出的冷却矿渣细密坚硬，工坊与建材署争相申请回用。',
      oceanDesc: '炉师发现热泉高炉排出的凝结矿渣异常致密耐压，工室与灰浆署各执一词。',
      choices: [
        { label: '调配高炉助燃鼓风', oceanLabel: '回注热泉增压流道', hint: '高炉精炼提效 55 秒并得铁矿 +90', oceanHint: '热泉高炉提效 55 秒并得铁砂 +90', effects: { buffs: { furnace: 55 }, res: { iron_ore: 90 } } },
        { label: '碾磨用作水泥基料', oceanLabel: '压磨用作水泥基料', hint: '石料 +190、灰浆水泥 +12', oceanHint: '玄武礁石 +190、火山灰水泥 +12', effects: { res: { stone: 190 }, crafts: { masonry: 12 } } },
        { label: '留存样品写入冶金志', oceanLabel: '留存样本录入铭典', hint: '科学 +260', oceanHint: '深海博物学 +260', effects: { res: { knowledge: 260 } } }
      ]
    },
    {
      id: 'ir_border_envoy', era: 3, reqTech: 'iron_infantry',
      tag: '外交密使', oceanTag: '海省密使',
      title: '邻省秘使夜访行营', oceanTitle: '外海省秘使密访总署',
      desc: '周边行省的资深使节秘密递来书信，试探帝国意图并暗示愿以边防情报换取礼遇。',
      oceanDesc: '周边海省的资深使节秘密递来声纹晶匣，试探海国意图并暗示愿以情报换礼遇。',
      choices: [
        { label: '厚礼款待释放善意', oceanLabel: '厚礼款待传递善意', cost: { gold: 220 }, hint: '所有独立行省敌意 -12，士气 +4%(35s)', oceanHint: '所有独立海省敌意 -12，士气 +4%(35s)', effects: { hstlAll: -12, moraleDelta: 4, moraleSec: 35 } },
        { label: '暗中收买窃取图册', oceanLabel: '暗中策反换取海图', hint: '独立行省动荡 +10%，科学 +250', oceanHint: '独立海省动荡 +10%，博物 +250', effects: { unrestAll: 10, res: { knowledge: 250 } } },
        { label: '陈兵列阵彰显国威', oceanLabel: '钢卫列阵彰显海威', hint: '全军战力 +14%(55s)', oceanHint: '钢甲战力 +14%(55s)', effects: { buffs: { drill: 55 } } }
      ]
    },
    {
      id: 'ir_power_surge', era: 3, reqTech: 'mechanical_power',
      tag: '动力急报', oceanTag: '强潮急报',
      title: '丰汛激流涌过轮机闸', oceanTitle: '深海强潮涌过涡轮闸',
      desc: '上游强劲水势顺谷奔涌而来，及时加固传动闸口即可大幅提升磨坊与机械效能。',
      oceanDesc: '强盛暖潮顺海谷奔涌而来，及时加固涡轮导流闸即可大幅提升潮汐动力。',
      choices: [
        { label: '加固轮机闸口蓄能', oceanLabel: '加固潮汐涡轮导流闸', cost: { lumber: 160 }, hint: '动力轮机提速 65 秒并收粮 +160', oceanHint: '潮汐轮机提速 65 秒并收藻贝 +160', effects: { buffs: { mill: 65 }, res: { food: 160 } } },
        { label: '引流漫灌帝国大庄园', oceanLabel: '引流滋养深海轮作藻场', hint: '立刻收获粮食 +280', oceanHint: '立刻收获藻贝 +280', effects: { res: { food: 280 } } }
      ]
    },
    {
      id: 'ir_academy_debate', era: 3, reqTech: 'imperial_academy',
      tag: '学术盛事', oceanTag: '博物盛事',
      title: '格物公开大辩论', oceanTitle: '深海博物公开大辩',
      desc: '两派学者围绕金属结晶、星轨力学与机械效率展开公开辩难，全城围观。',
      oceanDesc: '两派学者围绕合金晶格、洋流力学与涡轮效率展开公开辩难，全礁围观。',
      choices: [
        { label: '拨款资助实验仪器', oceanLabel: '拨款资助测绘晶仪', cost: { gold: 240 }, hint: '科学 +420 且科研提速 55 秒', oceanHint: '博物学 +420 且研习提速 55 秒', effects: { res: { knowledge: 420 }, buffs: { research: 55 } } },
        { label: '刊发辩论纪要广传', oceanLabel: '铭印辩论晶板广传', hint: '科研提速 50 秒、士气 +6%(40s)、科学 +180', oceanHint: '研习提速 50 秒、士气 +6%(40s)、博物 +180', effects: { buffs: { research: 50 }, moraleDelta: 6, moraleSec: 40, res: { knowledge: 180 } } }
      ]
    },
    {
      id: 'ir_mine_seepage', era: 3,
      tag: '井下险情', oceanTag: '裂谷险情',
      title: '深井渗水塌方预警', oceanTitle: '深谷岩层承压预警',
      desc: '深井铁矿下层巷道出现渗水异响，矿头紧急请示抢险方案。',
      oceanDesc: '裂谷深井下层出现高压岩缝异响，矿监紧急请示加固方案。',
      choices: [
        { label: '速调建材重木支护', oceanLabel: '速调巨藻玄武加固', cost: { lumber: 140, stone: 140 }, hint: '抢通富脉获铁矿 +190、煤炭 +95，士气 +4%(35s)', oceanHint: '抢通矿带获铁砂 +190、硫碳 +95，士气 +4%(35s)', effects: { res: { iron_ore: 190, coal: 95 }, moraleDelta: 4, moraleSec: 35 } },
        { label: '暂撤矿班安抚人心', oceanLabel: '暂撤矿班保全族人', hint: '零物资消耗，士气 +6%(35s)', oceanHint: '零物资消耗，士气 +6%(35s)', effects: { moraleDelta: 6, moraleSec: 35 } },
        { label: '记录深层地质水文', oceanLabel: '记录深谷岩压水文', hint: '转化为科学 +230', oceanHint: '转化为深海博物学 +230', effects: { res: { knowledge: 230 } } }
      ]
    },
    {
      id: 'ir_wandering_smith', era: 3, reqTech: 'bloomery_iron',
      tag: '奇才投奔', oceanTag: '巧匠来归',
      title: '流亡精锻匠师来归', oceanTitle: '远海流亡铸师来归',
      desc: '一位技艺卓绝的铁艺大师慕名而来，随身带着淬火秘法与半匣精密样图。',
      oceanDesc: '一位技艺卓绝的深海合金铸师慕名而来，随身带着承压淬炼秘法。',
      choices: [
        { label: '重金延聘入驻工坊', oceanLabel: '重金延聘入驻工室', cost: { gold: 220 }, hint: '工坊提速 65 秒并得熟铁锭 +16', oceanHint: '工室提速 65 秒并得淬海熟铁 +16', effects: { buffs: { craft: 65 }, crafts: { iron: 16 } } },
        { label: '收购样图归档学院', oceanLabel: '收购样板归档博物院', hint: '收获科学 +290', oceanHint: '收获深海博物学 +290', effects: { res: { knowledge: 290 } } },
        { label: '赐居田舍安家落户', oceanLabel: '赐居礁舍安家落户', hint: '人口增长进度 +55%、士气 +5%(35s)', oceanHint: '人口增长进度 +55%、士气 +5%(35s)', effects: { popProgress: 0.55, moraleDelta: 5, moraleSec: 35 } }
      ]
    },
    {
      id: 'ir_lens_flaw', era: 3, reqTech: 'glass_blowing',
      tag: '光学精密', oceanTag: '晶镜精密',
      title: '巨型光学镜坯暗纹', oceanTitle: '巨型耐压晶坯暗纹',
      desc: '刚退火的大型光学玻璃镜坯边缘出现细微气泡，如何处置考验匠心。',
      oceanDesc: '刚成型的巨型耐压晶镜边缘出现细微流纹，如何处置考验深海匠心。',
      choices: [
        { label: '重熔精磨攻克缺陷', oceanLabel: '加压重熔精磨晶镜', cost: { coal: 120 }, hint: '光学玻璃 +10、科学 +280、科研提速 50 秒', oceanHint: '热泉晶镜 +10、博物 +280、研习提速 50 秒', effects: { crafts: { glass: 10 }, res: { knowledge: 280 }, buffs: { research: 50 } } },
        { label: '改作街巷明灯灯罩', oceanLabel: '改作礁厦明核灯罩', hint: '士气 +8%(45s)', oceanHint: '士气 +8%(45s)', effects: { moraleDelta: 8, moraleSec: 45 } },
        { label: '拆解回收矿料铸币', oceanLabel: '拆解回收矿料铭币', hint: '石料 +180、金币 +280', oceanHint: '玄武礁石 +180、铭币 +280', effects: { res: { stone: 180, gold: 280 } } }
      ]
    },
    {
      id: 'ir_granary_inspect', era: 3,
      tag: '仓储丰稔', oceanTag: '保鲜丰汛',
      title: '粮库大检与余粮调剂', oceanTitle: '钢仓大检与藻贝调剂',
      desc: '清点钢箍粮库发现结余颇丰，底层余粮亟待翻整或趁市价调剂。',
      oceanDesc: '清点钢骨保鲜仓发现本季藻贝结余颇丰，底层储仓亟待换流或调剂。',
      choices: [
        { label: '开仓犒赏全境子民', oceanLabel: '开仓犒赏全海族人', hint: '开启 40 秒盛典士气 (+14% · 上限 +8%)', oceanHint: '开启 40 秒深海欢庆 (+14% · 上限 +8%)', effects: { buffs: { festival: 40 } } },
        { label: '钢仓通风精封留储', oceanLabel: '冷流换水精封保鲜', hint: '抗腐 65 秒并补收粮 +220', oceanHint: '保鲜 65 秒并补收藻贝 +220', effects: { buffs: { silo: 65 }, res: { food: 220 } } },
        { label: '趁市价高企调出换币', oceanLabel: '趁洋流旺季调出换币', hint: '国库入账金币 +340', oceanHint: '国库入账铭币 +340', effects: { res: { gold: 340 } } }
      ]
    },
    {
      id: 'ir_smuggler_ring', era: 3, reqTech: 'grand_harbor_tech',
      tag: '港务暗流', oceanTag: '洋流暗线',
      title: '大港暗夜走私暗线', oceanTitle: '总港暗流走私暗线',
      desc: '港务巡逻截获绕过关税的秘运商线，满载铁矿、铸币与邻省密信。',
      oceanDesc: '总港巡逻截获绕过关税的暗流货线，满载铁砂、铭币与海省密匣。',
      choices: [
        { label: '尽数充公充实国库', oceanLabel: '尽数充公充实国库', hint: '金币 +420、铁矿 +165', oceanHint: '铭币 +420、裂谷铁砂 +165', effects: { res: { gold: 420, iron_ore: 165 } } },
        { label: '招安暗线化作密探', oceanLabel: '招安暗线化作情报网', hint: '独立行省敌意 -10、动荡 +10%，科学 +240', oceanHint: '独立海省敌意 -10、动荡 +10%，博物 +240', effects: { hstlAll: -10, unrestAll: 10, res: { knowledge: 240 } } },
        { label: '公开法办整肃港纪', oceanLabel: '公开法办整肃港纪', hint: '士气 +8%(50s)', oceanHint: '士气 +8%(50s)', effects: { moraleDelta: 8, moraleSec: 50 } }
      ]
    },
    {
      id: 'ir_steam_demo', era: 3, reqTech: 'steel_carburizing',
      tag: '机械黎明', oceanTag: '动力黎明',
      title: '高压机械公开演示', oceanTitle: '超压涡轮公开演示',
      desc: '工程师在广场架起实验压气曲柄装置，引来学者、巨贾与工匠争相观摩。',
      oceanDesc: '工程师在广场架起实验热泉涡轮装置，引来博物学者、海商与工匠围观。',
      choices: [
        { label: '由国库赞助公开实验', oceanLabel: '由国库赞助公开试机', cost: { gold: 320 }, hint: '科学 +520 且高炉/科研双重提速 50 秒', oceanHint: '博物 +520 且高炉/研习双重提速 50 秒', effects: { res: { knowledge: 520 }, buffs: { furnace: 50, research: 50 } } },
        { label: '向商会颁发专利许可', oceanLabel: '向商盟颁发工艺许可', hint: '国库入账金币 +480', oceanHint: '国库入账铭币 +480', effects: { res: { gold: 480 } } },
        { label: '转投高炉冶炼测试', oceanLabel: '转投热泉冶炼测试', hint: '铁矿 +140、煤炭 +130、精钢 +14', oceanHint: '铁砂 +140、硫碳 +130、合金钢 +14', effects: { res: { iron_ore: 140, coal: 130 }, crafts: { steel: 14 } } }
      ]
    },
    {
      id: 'ir_winter_relief', era: 3,
      tag: '岁寒民生', oceanTag: '寒流民生',
      title: '岁寒明灯济民策', oceanTitle: '深海寒流暖舱济民',
      desc: '寒意渐浓，城区灯火通明，元老与工师联名呈上越冬安民与工坊稳产方略。',
      oceanDesc: '寒流涌至，礁厦明核齐亮，长老与工师联名呈上深海暖舱安民与工室稳产方略。',
      choices: [
        { label: '发放越冬粮饷暖人心', oceanLabel: '发放寒流藻贝暖礁心', cost: { food: 180 }, hint: '开启 45 秒盛典士气并增人口进度 +50%', oceanHint: '开启 45 秒欢庆士气并增人口进度 +50%', effects: { buffs: { festival: 45 }, popProgress: 0.50 } },
        { label: '兴办官营冬工坊', oceanLabel: '兴办官营暖流工室', cost: { gold: 180 }, hint: '工坊提速 55 秒、石料 +160、建材 +160', oceanHint: '工室提速 55 秒、礁石 +160、巨藻 +160', effects: { buffs: { craft: 55 }, res: { stone: 160, lumber: 160 } } },
        { label: '发行越冬建设公债', oceanLabel: '发行寒流建设铭券', hint: '立即筹得应急金币 +330', oceanHint: '立即筹得应急铭币 +330', effects: { res: { gold: 330 } } }
      ]
    }
  ];

  // =========================================================================
  // 13. 平滑连续四季轮转（0.0 → 4.0，零生硬昼夜切黑）、天气与袭扰模板
  // =========================================================================
  const DAYS_PER_SEASON = 20;
  const SECONDS_PER_DAY = 4.5;
  const SECONDS_PER_SEASON = 90.0;

  const SEASONS = [
    {
      id: 'spring', name: '春季', icon: '🌸', oceanIcon: '🌊',
      chip: '🌸 春季 · 融雪开耕', oceanChip: '🌊 春季 · 暖流初涌',
      foodMult: 1.12, winterCold: false, summerHeat: false,
      desc: '春风化雪，万物萌发，食源产出 +12%', oceanDesc: '暖流初涌，浮游繁盛，藻贝产出 +12%'
    },
    {
      id: 'summer', name: '夏季', icon: '☀', oceanIcon: '☀',
      chip: '☀ 夏季 · 盛阳丰茂', oceanChip: '☀ 夏季 · 透亮碧流',
      foodMult: 1.08, winterCold: false, summerHeat: true,
      desc: '盛阳丰沛，商贸兴旺，偶发酷旱', oceanDesc: '上层透光充沛，洋流商贸兴旺，偶发贫营养期'
    },
    {
      id: 'autumn', name: '秋季', icon: '🍁', oceanIcon: '🪸',
      chip: '🍁 秋季 · 金秋丰收', oceanChip: '🪸 秋季 · 琥珀丰汛',
      foodMult: 1.18, winterCold: false, summerHeat: false,
      desc: '金秋丰收冶铸季，食源收获 +18%', oceanDesc: '琥珀丰汛洋流季，藻贝收成 +18%'
    },
    {
      id: 'winter', name: '冬季', icon: '❄', oceanIcon: '❄',
      chip: '❄ 冬季 · 霜雪明灯', oceanChip: '❄ 冬季 · 寒流明核',
      foodMult: 0.76, winterCold: true, summerHeat: false,
      desc: '霜雪明灯季，食源 -24%，怕冷物种受影响，灯火照亮冬日',
      oceanDesc: '深海寒流明核季，藻贝 -24%，怕冷物种受影响，明核照耀礁群'
    }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   landName: '晴朗', oceanName: '透亮暖流', icon: '☀',  prodMult: 1.02, moraleMod: 3,  isSunny: true,  isWet: false, isDrought: false, isCold: false },
    cloudy:  { id: 'cloudy',  landName: '多云', oceanName: '平稳暗流', icon: '☁',  prodMult: 1.00, moraleMod: 0,  isSunny: false, isWet: false, isDrought: false, isCold: false },
    rain:    { id: 'rain',    landName: '细雨', oceanName: '丰沛洋流', icon: '🌧', prodMult: 0.97, moraleMod: -3, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    storm:   { id: 'storm',   landName: '骤雨', oceanName: '深海浊流', icon: '⛈', prodMult: 0.91, moraleMod: -6, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    drought: { id: 'drought', landName: '旱情', oceanName: '贫营养期', icon: '🏜', prodMult: 0.93, moraleMod: -4, isSunny: true,  isWet: false, isDrought: true,  isCold: false },
    snow:    { id: 'snow',    landName: '霜雪', oceanName: '深海寒流', icon: '❄',  prodMult: 0.89, moraleMod: -5, isSunny: false, isWet: false, isDrought: false, isCold: true  }
  };

  const RAID_TEMPLATES = {
    1: {
      land: [
        { id: 'boar',    name: '饥饿野猪群', power: 16, zone: 'farm',   loot: { food: 48, furs: 18 }, sprite: 'spr_raider_land' },
        { id: 'wolves',  name: '荒野掠食兽群', power: 26, zone: 'river',  loot: { food: 68, furs: 28 }, sprite: 'spr_raider_land' }
      ],
      ocean: [
        { id: 'shark',   name: '巡游古鲨群', power: 16, zone: 'river',  loot: { food: 48, furs: 18 }, sprite: 'spr_raider_ocean' },
        { id: 'crab',    name: '巨螯礁蟹群', power: 26, zone: 'farm',   loot: { food: 68, stone: 42 }, sprite: 'spr_raider_ocean' }
      ]
    },
    2: {
      land: [
        { id: 'bandits', name: '商道掠夺帮', power: 36, zone: 'river',  loot: { gold: 95, copper: 42, tin: 22 }, sprite: 'spr_raider_land' },
        { id: 'raiders', name: '邻邦青铜游哨', power: 54, zone: 'quarry', loot: { gold: 145, copper: 64, tin: 38 }, sprite: 'spr_raider_land' }
      ],
      ocean: [
        { id: 'pirates', name: '洋流劫掠游团', power: 36, zone: 'river',  loot: { gold: 95, copper: 42, tin: 22 }, sprite: 'spr_raider_ocean' },
        { id: 'raiders', name: '邻礁重甲巡队', power: 54, zone: 'quarry', loot: { gold: 145, copper: 64, tin: 38 }, sprite: 'spr_raider_ocean' }
      ]
    },
    3: {
      land: [
        { id: 'raiders', name: '邻省铁甲游哨', power: 62, zone: 'quarry', loot: { gold: 180, iron_ore: 95, coal: 55 }, sprite: 'spr_raider_land' },
        { id: 'warband', name: '敌省重装先锋', power: 86, zone: 'river',  loot: { gold: 260, iron_ore: 135, coal: 80 }, sprite: 'spr_raider_land' }
      ],
      ocean: [
        { id: 'raiders', name: '裂谷钢甲游团', power: 62, zone: 'quarry', loot: { gold: 180, iron_ore: 95, coal: 55 }, sprite: 'spr_raider_ocean' },
        { id: 'warband', name: '敌省重甲先遣队', power: 86, zone: 'river',  loot: { gold: 260, iron_ore: 135, coal: 80 }, sprite: 'spr_raider_ocean' }
      ]
    }
  };

  // =========================================================================
  // 14. 索引表与动态原地升级显示辅助函数
  // =========================================================================
  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));
  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const BUILDING_CAT_BY_ID = Object.fromEntries(BUILDING_CATEGORIES.map(c => [c.id, c]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));
  const GOV_BY_ID = Object.fromEntries(GOVERNMENTS.map(g => [g.id, g]));
  const NEIGHBOR_BY_ID = Object.fromEntries(NEIGHBORS.map(n => [n.id, n]));
  const DOCTRINE_BY_ID = Object.fromEntries(DOCTRINES.map(d => [d.id, d]));
  const DILEMMA_BY_ID = Object.fromEntries(DILEMMA_EVENTS.map(e => [e.id, e]));
  const POWER_MODULE_BY_ID = Object.fromEntries(POWER_MODULES.map(m => [m.id, m]));
  const BARTER_BY_ID = Object.fromEntries(BARTER_TRADES.map(t => [t.id, t]));
  const SCOUT_BY_ID = Object.fromEntries(SCOUT_MISSIONS.map(m => [m.id, m]));

  // 获取建筑当前原地升级阶段（0, 1, 2）与属性
  function getBuildingTier(bldId, state) {
    const def = BUILDING_BY_ID[bldId];
    if (!def || !def.tiers || !def.tiers.length) return { tierIndex: 0, tier: null };
    const techs = (state && state.techs) || {};
    let idx = 0;
    for (let i = 1; i < def.tiers.length; i++) {
      const ut = def.tiers[i].upgradeTech;
      if (!ut || techs[ut]) idx = i;
    }
    return { tierIndex: idx, tier: def.tiers[idx], maxTiers: def.tiers.length };
  }

  function getBuildingDisplay(bldId, state, profile) {
    const def = BUILDING_BY_ID[bldId];
    const { tierIndex, tier, maxTiers } = getBuildingTier(bldId, state);
    if (!def || !tier) return { name: bldId, desc: '', shortFx: '', sprite: 'bld_hut', tierIndex: 0, maxTiers: 1, stats: {} };
    const isAq = !!(profile && profile.isAquatic);
    let name = isAq ? tier.oceanName : tier.landName;
    let sprite = isAq ? tier.oceanSprite : tier.sprite;
    if (!isAq && bldId === 'housing' && tierIndex === 0 && profile) {
      if (profile.isFungi) { name = '菌丝居穴'; sprite = 'bld_hut_fungi'; }
      else if (profile.isPlant) { name = '树冠庇所'; sprite = 'bld_hut_plant'; }
      else if (profile.isAvian) { name = '高枝巢居'; sprite = 'bld_hut_avian'; }
    }
    if (!isAq && bldId === 'granary' && tierIndex === 0 && profile && profile.isFungi) {
      sprite = 'bld_granary_fungi';
    }
    return {
      id: bldId,
      name,
      desc: isAq ? tier.oceanDesc : tier.desc,
      shortFx: isAq ? tier.oceanShortFx : tier.shortFx,
      sprite,
      tierIndex,
      tierNum: tierIndex + 1,
      maxTiers,
      stats: tier.stats || {}
    };
  }

  function getCraftDisplay(craftId, state, profile) {
    const def = CRAFT_RES_BY_ID[craftId];
    if (!def) return { id: craftId, name: craftId, icon: '', desc: '', eraLevel: 1 };
    const isAq = !!(profile && profile.isAquatic);
    const techs = (state && state.techs) || {};
    let lv = 1;
    if (def.upgradeTechs) {
      if (def.upgradeTechs[3] && techs[def.upgradeTechs[3]]) lv = 3;
      else if (def.upgradeTechs[2] && techs[def.upgradeTechs[2]]) lv = 2;
    } else {
      lv = Math.max(1, Math.min(3, (state && state.era) || 1));
    }
    const en = (def.eraNames && def.eraNames[lv]) || { land: craftId, ocean: craftId, icon: '' };
    return {
      id: craftId,
      name: isAq ? en.ocean : en.land,
      icon: en.icon || '',
      desc: isAq ? def.oceanDesc : def.desc,
      eraLevel: lv
    };
  }

  function getJobDisplay(jobId, state, profile) {
    const def = JOB_BY_ID[jobId];
    if (!def) return { id: jobId, name: jobId, desc: '' };
    const isAq = !!(profile && profile.isAquatic);
    const era = Math.max(1, Math.min(3, (state && state.era) || 1));
    let name = isAq ? def.oceanName : def.defaultName;
    if (def.eraNames && def.eraNames[era]) {
      name = isAq ? def.eraNames[era].ocean : def.eraNames[era].land;
    }
    if (!isAq && jobId === 'farmer' && profile) {
      if (profile.isFungi) name = '育菌农';
      else if (profile.isCarnivore) name = '牧猎农';
      else if (profile.isPlant) name = '育土农';
    }
    return {
      id: jobId,
      name,
      desc: isAq ? def.oceanDesc : def.desc
    };
  }

  function isZoneUnlocked(zoneId, state) {
    if (zoneId === 'overview') return true;
    const z = ZONE_BY_ID[zoneId];
    if (!z) return false;
    if (!z.unlockTech) return true;
    return !!(state && state.techs && state.techs[z.unlockTech]);
  }

  function getZoneDisplayName(zoneId, state, profile) {
    if (zoneId === 'overview') return '文明总览';
    const z = ZONE_BY_ID[zoneId];
    if (!z) return zoneId;
    const isAq = !!(profile && profile.isAquatic);
    const era = Math.max(1, Math.min(3, (state && state.era) || 1));
    const entry = (z.eraNames && z.eraNames[era]) || { land: zoneId, ocean: zoneId };
    return isAq ? entry.ocean : entry.land;
  }

  function getZoneHint(zoneId, state, profile) {
    const z = ZONE_BY_ID[zoneId];
    if (!z) return '';
    const isAq = !!(profile && profile.isAquatic);
    const era = Math.max(1, Math.min(3, (state && state.era) || 1));
    const entry = (z.eraHints && z.eraHints[era]) || { land: '', ocean: '' };
    return isAq ? entry.ocean : entry.land;
  }

  function getZoneUnlockInfo(zoneId, profile) {
    const z = ZONE_BY_ID[zoneId];
    if (!z || !z.unlockTech) return { unlockedByDefault: true, techId: null, techName: '' };
    const t = TECH_BY_ID[z.unlockTech];
    const tv = getTechDisplay(t, profile);
    return { unlockedByDefault: false, techId: z.unlockTech, techName: tv.name };
  }

  function getTribeProfile(origin) {
    const spId = origin && origin.speciesId ? origin.speciesId : 'homo_sapiens';
    const isAquatic = SHARED.isAquaticSpecies(spId);
    const isFungi = SHARED.isFungiSpecies(spId);
    const isCarnivore = SHARED.isCarnivoreSpecies(spId);
    const isPlant = SHARED.isPlantSpecies(spId);
    const isAvian = SHARED.isAvianSpecies(spId);

    const resNames = {};
    const resDescs = {};
    for (const r of BASE_RESOURCES) {
      resNames[r.id] = isAquatic ? r.oceanName : r.defaultName;
      resDescs[r.id] = isAquatic ? r.oceanDesc : r.desc;
    }
    if (!isAquatic) {
      if (isFungi) resNames.food = '菌落粮产';
      else if (isCarnivore) resNames.food = '鲜肉粮储';
      if (isPlant) resNames.lumber = '共生韧木';
    }

    const manualLabels = {
      food: isAquatic ? '采收藻贝' : (isFungi ? '采收菌粮' : (isCarnivore ? '围猎补粮' : '采集食源')),
      lumber: isAquatic ? '割巨藻木' : (isPlant ? '采收韧木' : '采伐建材'),
      stone: isAquatic ? '采玄武岩' : '开采石料',
      ore: isAquatic ? '采裂谷矿砂' : '开采金属矿'
    };

    return {
      theme: isAquatic ? 'ocean' : 'land',
      isAquatic,
      isFungi,
      isCarnivore,
      isPlant,
      isAvian,
      resNames,
      resDescs,
      manualLabels
    };
  }

  function getTechDisplay(tech, profile) {
    if (!tech) return { name: '', desc: '', effectTag: '', goalHint: '' };
    const isAq = !!(profile && profile.isAquatic);
    const ov = isAq && tech.ocean;
    return {
      name: (ov && ov.name) || tech.name,
      desc: (ov && ov.desc) || tech.desc,
      effectTag: (ov && ov.effectTag) || tech.effectTag,
      goalHint: (ov && ov.goalHint) || tech.goalHint
    };
  }

  function getWonderDisplay(wonderKey, profile) {
    const w = WONDERS[wonderKey];
    if (!w) return { name: '', subtitle: '', stages: [] };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: w.id,
      era: w.era,
      unlockTech: w.unlockTech,
      name: isAq ? w.oceanName : w.landName,
      subtitle: isAq ? w.oceanSubtitle : w.landSubtitle,
      stages: w.stages.map(st => ({
        stage: st.stage,
        name: isAq ? st.oceanName : st.name,
        desc: isAq ? st.oceanDesc : st.desc,
        cost: st.cost,
        rewardTag: isAq ? st.oceanRewardTag : st.rewardTag
      }))
    };
  }

  function getGovDisplay(gov, profile) {
    if (!gov) return { id: '', name: '', shortTag: '', pros: '', cons: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: gov.id,
      era: gov.era,
      name: (isAq && gov.oceanName) || gov.name,
      shortTag: (isAq && gov.oceanShortTag) || gov.shortTag,
      pros: (isAq && gov.oceanPros) || gov.pros,
      cons: (isAq && gov.oceanCons) || gov.cons
    };
  }

  function getNeighborDisplay(nb, state, profile) {
    if (!nb) return { id: '', name: '', specialty: '' };
    const isAq = !!(profile && profile.isAquatic);
    const isIron = !!(state && state.era >= 3);
    return {
      id: nb.id,
      name: isIron ? (isAq ? nb.era3OceanName : nb.era3Name) : (isAq ? nb.era2OceanName : nb.era2Name),
      specialty: isAq ? nb.oceanSpecialty : nb.specialty
    };
  }

  function getDoctrineForkDisplay(fork, profile) {
    if (!fork) return { id: '', title: '', era: 1, choices: [] };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: fork.id,
      era: fork.era,
      unlockTech: fork.unlockTech,
      title: (isAq && fork.oceanTitle) || fork.title,
      choices: (fork.choices || []).map(c => getDoctrineChoiceDisplay(c, profile))
    };
  }

  function getDoctrineChoiceDisplay(choice, profile) {
    if (!choice) return { id: '', name: '', shortStat: '', desc: '', effectTag: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: choice.id,
      name: (isAq && choice.oceanName) || choice.name,
      shortStat: (isAq && choice.oceanShortStat) || choice.shortStat,
      desc: (isAq && choice.oceanDesc) || choice.desc,
      effectTag: (isAq && choice.oceanEffectTag) || choice.effectTag
    };
  }

  function getDilemmaEventDisplay(ev, profile) {
    if (!ev) return { id: '', tag: '', title: '', desc: '', choices: [] };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: ev.id,
      era: ev.era,
      tag: (isAq && ev.oceanTag) || ev.tag,
      title: (isAq && ev.oceanTitle) || ev.title,
      desc: (isAq && ev.oceanDesc) || ev.desc,
      choices: (ev.choices || []).map(ch => ({
        label: (isAq && ch.oceanLabel) || ch.label,
        hint: (isAq && ch.oceanHint) || ch.hint,
        cost: ch.cost || null,
        effects: ch.effects || {}
      }))
    };
  }

  function getPowerModuleDisplay(pm, profile) {
    if (!pm) return { id: '', mw: 0, name: '', effect: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: pm.id,
      mw: pm.mw,
      name: (isAq && pm.oceanName) || pm.name,
      effect: (isAq && pm.oceanEffect) || pm.effect
    };
  }

  // =========================================================================
  // 15. 23 物种 + 9 类群 + 6 地形 + 早期印记 完整跨时代特质数值引擎（零水下禁用词）
  // =========================================================================
  function computeTraitModifiers(origin) {
    const sp = SHARED.getSpeciesById(origin && origin.speciesId) || SHARED.SPECIES_CATALOG[0];
    const genus = SHARED.getGenusById(sp.genusId) || SHARED.GENERA[0];
    const hab = SHARED.getHabitatById(origin && origin.habitat) || SHARED.HABITAT_OPTIONS[0];
    const imprintIds = Array.isArray(origin && origin.imprints) ? origin.imprints : [];
    const crises = Array.isArray(origin && origin.crisesSurvived) ? origin.crisesSurvived : [];
    const isAq = SHARED.isAquaticSpecies(sp.id);

    const mods = {
      allProdMult: 1.0,
      foodMult: 1.0,
      farmMult: 1.0,
      huntMult: 1.0,
      lumberMult: 1.0,
      stoneMult: 1.0,
      fursMult: 1.0,
      oreMult: 1.0,
      coalMult: 1.0,
      goldMult: 1.0,
      knowledgeMult: 1.0,
      gatherClickMult: 1.0,

      craftMult: 1.0,
      craftSpeedMult: 1.0,
      metalCraftMult: 1.0,
      glassCraftMult: 1.0,

      buildCostMult: 1.0,
      stoneBuildCostMult: 1.0,
      techCostMult: 1.0,
      fireSmeltCostMult: 1.0,
      costScaleDelta: 0.0,

      capMult: 1.0,
      knowledgeCapMult: 1.0,
      housingCapMult: 1.0,
      popGrowthMult: 1.0,
      foodConsumeMult: 1.0,
      spoilageMult: 1.0,
      queueCapBonus: sp.queueBonus || 0,
      queueSpeedMult: 1.0,

      armyPowerMult: 1.0,
      raidLossMult: 1.0,
      raidLootMult: 1.0,
      raidWarnMult: 1.0,
      scoutSpeedMult: 1.0,
      tradeDiscountMult: 1.0,
      tradeVolumeMult: 1.0,

      moraleBonus: 0,
      overcrowdMoralePenaltyMult: 1.0,
      winterStormProdMult: 1.0,
      sunnyDayProdMult: 1.0,
      sunnyFoodConsumeMult: 1.0,
      droughtFoodConsumeMult: 1.0,
      cloudyRainProdMult: 1.0,
      rainProdMult: 1.0,
      winterPenaltyMult: 1.0,
      summerProdBonus: 0.0,
      weatherPenaltyMult: 1.0,
      droughtChanceBonus: 0.0,
      winterExtraCold: false,

      snowImmune: false,
      winterImmune: false,
      droughtImmune: false,
      rainMoraleImmune: isAq,
      terrainPenaltyImmune: false,
      stoneToFoodBonus: false,
      fungiCompostBonus: false,
      sappyStoneRate: 0.0,

      activeEffectsList: []
    };

    const pushFx = (source, name, desc, tone) => {
      mods.activeEffectsList.push({ source, name, desc, tone });
    };

    // A. 9 类群共性
    switch (genus.id) {
      case 'humanoid':
        mods.craftMult *= 1.06;
        mods.buildCostMult *= 0.95;
        mods.terrainPenaltyImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '成品精炼 +6%、建造省 5%，免疫不利地形减产', 'pos');
        break;
      case 'carnivora':
        mods.huntMult *= 1.18;
        mods.armyPowerMult *= 1.15;
        mods.raidLootMult *= 1.16;
        mods.snowImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '渔猎 +18%、军力 +15%、战利品 +16%，风雪不减速', 'pos');
        break;
      case 'reptilian':
        mods.foodConsumeMult *= 0.86;
        mods.raidLossMult *= 0.85;
        pushFx('类群共性', genus.sharedTrait.name, '人口口粮消耗 -14%，遭袭损失 -15%', 'pos');
        break;
      case 'avian':
        mods.stoneBuildCostMult *= 0.88;
        mods.raidWarnMult *= 2.0;
        pushFx('类群共性', genus.sharedTrait.name, '工程石料花费 -12%，袭扰预警翻倍', 'pos');
        break;
      case 'insectoid':
        mods.costScaleDelta -= 0.01;
        mods.overcrowdMoralePenaltyMult *= 0.5;
        pushFx('类群共性', genus.sharedTrait.name, '建筑涨价指数 -0.01，高人口拥挤士气压力减半', 'pos');
        break;
      case 'aquatic_symbiotic':
        mods.foodMult *= 1.12;
        mods.craftMult *= 1.06;
        pushFx('类群共性', genus.sharedTrait.name, '藻贝产粮 +12%、深海精炼 +6%，免疫浊流士气减益', 'pos');
        break;
      case 'amphibian':
        mods.foodMult *= 1.10;
        mods.tradeVolumeMult *= 1.12;
        mods.gatherClickMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '食源 +10%、商路运量 +12%、亲手采集 +12%', 'pos');
        break;
      case 'plant':
        mods.foodConsumeMult *= 0.80;
        mods.sappyStoneRate += 0.14;
        pushFx('类群共性', genus.sharedTrait.name, isAq ? '口粮需求 -20%，根系矿化附带稳定玄武岩产出' : '口粮需求 -20%，根系矿化附带稳定石料产出', 'pos');
        break;
      case 'fungi':
        mods.spoilageMult *= 0.70;
        mods.fungiCompostBonus = true;
        mods.farmMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '菌肥循环令食源 +12%，余粮腐败 -30%', 'pos');
        break;
    }

    // B. 23 物种专属（2 正 + 1 负）
    switch (sp.id) {
      case 'homo_sapiens':
        mods.techCostMult *= 0.92;
        mods.allProdMult *= 1.02;
        mods.moraleBonus += 3;
        mods.armyPowerMult *= 0.92;
        pushFx('种族优点', '善于创造', '全部科技研究花费 -8%', 'pos');
        pushFx('种族优点', '适应力强', '全文明产出 +2%，基础士气 +3%', 'pos');
        pushFx('种族短板', '想法太多', '常备军力 -8%', 'neg');
        break;
      case 'homo_borealis':
        mods.winterPenaltyMult *= 0.50;
        mods.stoneMult *= 1.16;
        mods.oreMult *= 1.12;
        mods.coalMult *= 1.10;
        mods.metalCraftMult *= 1.08;
        mods.foodConsumeMult *= 1.14;
        pushFx('种族优点', '耐寒体格', '冬季减产减半，采石 +16%、金属采矿 +12%', 'pos');
        pushFx('种族优点', '打磨老手', '工具与金属冶炼 +8%', 'pos');
        pushFx('种族短板', '饭量大', '全文明口粮消耗 +14%', 'neg');
        break;
      case 'lupine':
        mods.armyPowerMult *= 1.24;
        mods.tradeVolumeMult *= 1.18;
        mods.scoutSpeedMult *= 1.20;
        mods.raidLootMult *= 1.20;
        mods.farmMult *= 0.85;
        pushFx('种族优点', '狼群围猎', '军力 +24%，战利品 +20%', 'pos');
        pushFx('种族优点', '长途奔袭', '探路提速 +20%，商路运量 +18%', 'pos');
        pushFx('种族短板', '只爱吃肉', '农田效率 -15%', 'neg');
        break;
      case 'felid':
        mods.winterStormProdMult *= 1.18;
        mods.craftMult *= 1.08;
        mods.knowledgeMult *= 1.10;
        mods.lumberMult *= 0.88;
        mods.stoneMult *= 0.88;
        pushFx('种族优点', '寒冬敏锐', '冬季与风雨天全产出 +18%', 'pos');
        pushFx('种族优点', '手巧好奇', '精工成品 +8%、知识科学 +10%', 'pos');
        pushFx('种族短板', '不爱苦力', '采木与采石速度 -12%', 'neg');
        break;
      case 'gecko':
        mods.raidLossMult *= 0.65;
        mods.stoneMult *= 1.12;
        mods.oreMult *= 1.12;
        mods.craftMult *= 1.06;
        mods.winterPenaltyMult *= 1.38;
        mods.summerProdBonus += 0.08;
        pushFx('种族优点', '变色伪装', '遭袭损失 -35%', 'pos');
        pushFx('种族优点', '飞檐走壁', '采石采矿 +12%，成品 +6%', 'pos');
        pushFx('种族短板', '冷血怕冻', '冬季减产加重（夏季反增 +8%）', 'neg');
        break;
      case 'tortoisan':
        mods.raidLossMult *= 0.55;
        mods.capMult *= 1.16;
        mods.knowledgeMult *= 1.12;
        mods.popGrowthMult *= 0.86;
        mods.queueSpeedMult *= 0.85;
        pushFx('种族优点', '厚重龟壳', '遭袭损失 -45%，全文明库容 +16%', 'pos');
        pushFx('种族优点', '长寿积累', '知识与科学产出 +12%', 'pos');
        pushFx('种族短板', '慢性子', '人口增长与队列速度 -14%', 'neg');
        break;
      case 'corvid':
        mods.knowledgeCapMult *= 1.15;
        mods.knowledgeMult *= 1.08;
        mods.spoilageMult *= 0.50;
        mods.craftMult *= 1.07;
        mods.goldMult *= 1.08;
        mods.raidLossMult *= 1.18;
        pushFx('种族优点', '爱攒余粮', '知识上限 +15%、产出 +8%，余粮腐败减半，税收 +8%', 'pos');
        pushFx('种族优点', '巧嘴造物', '工匠成品产出 +7%', 'pos');
        pushFx('种族短板', '骨头较脆', '遭袭损失 +18%', 'neg');
        break;
      case 'pterosaur':
        mods.tradeVolumeMult *= 1.24;
        mods.tradeDiscountMult *= 0.90;
        mods.allProdMult *= 1.03;
        mods.moraleBonus += 4;
        mods.oreMult *= 0.85;
        mods.coalMult *= 0.88;
        pushFx('种族优点', '乘风滑翔', '被动商路运量 +24%、市场采购 -10%', 'pos');
        pushFx('种族优点', '高氧肺活量', '全局产出 +3%，士气 +4%', 'pos');
        pushFx('种族短板', '怕钻山洞', '金属采矿 -15%，采煤 -12%', 'neg');
        break;
      case 'antid':
        mods.popGrowthMult *= 1.28;
        mods.stoneMult *= 1.15;
        mods.oreMult *= 1.15;
        mods.coalMult *= 1.14;
        mods.buildCostMult *= 0.95;
        mods.techCostMult *= 1.10;
        pushFx('种族优点', '极速繁殖', '人口增长速度 +28%', 'pos');
        pushFx('种族优点', '擅长挖洞', '采石采矿 +15%、建筑造价 -5%', 'pos');
        pushFx('种族短板', '按部就班', '科技研究花费 +10%', 'neg');
        break;
      case 'mantis':
        mods.metalCraftMult *= 1.12;
        mods.armyPowerMult *= 1.24;
        mods.raidLootMult *= 1.28;
        mods.housingCapMult *= 0.88;
        pushFx('种族优点', '快刀前肢', '工具与金属冶炼 +12%，军力 +24%', 'pos');
        pushFx('种族优点', '以战养战', '突袭与击退战利品 +28%', 'pos');
        pushFx('种族短板', '独来独往', '住房人口上限 -12%', 'neg');
        break;
      case 'octigoran':
        mods.queueCapBonus = Math.max(mods.queueCapBonus, 2);
        mods.craftMult *= 1.09;
        mods.knowledgeMult *= 1.10;
        mods.fireSmeltCostMult *= 1.08;
        pushFx('种族优点', '八腕多开', '建造队列上限 +2（总计 7 格），深海精炼 +9%', 'pos');
        pushFx('种族优点', '变色交流', '潮汐铭典与深海博物学 +10%', 'pos');
        pushFx('种族短板', '离不开水', '深海超高温熔炼设施多花 8%', 'neg');
        break;
      case 'chlorosalamander':
        mods.sunnyFoodConsumeMult *= 0.75;
        mods.raidLossMult *= 0.60;
        mods.cloudyRainProdMult *= 0.88;
        pushFx('种族优点', '晒太阳顶饿', '晴朗天气口粮消耗 -25%', 'pos');
        pushFx('种族优点', '断肢再生', '遭袭损失 -40%', 'pos');
        pushFx('种族短板', '怕阴雨天', '阴雨或霜雪天产出 -12%', 'neg');
        break;
      case 'teuthid':
        mods.winterStormProdMult *= 1.14;
        mods.knowledgeMult *= 1.12;
        mods.armyPowerMult *= 1.20;
        mods.raidLossMult *= 1.20;
        pushFx('种族优点', '深流敏锐', '寒流与浊流期产出 +14%，深海铭典与博物 +12%', 'pos');
        pushFx('种族优点', '成群结队', '深海卫团战力 +20%', 'pos');
        pushFx('种族短板', '身子软', '遭袭损失 +20%', 'neg');
        break;
      case 'carcinid':
        mods.raidLossMult *= 0.65;
        mods.armyPowerMult *= 1.18;
        mods.buildCostMult *= 0.94;
        mods.tradeVolumeMult *= 0.90;
        pushFx('种族优点', '重甲护身', '遭袭损失 -35%，深海战力 +18%', 'pos');
        pushFx('种族优点', '潮汐筑巢', '全海国建筑造价 -6%', 'pos');
        pushFx('种族短板', '横着走路', '洋流商路运量 -10%', 'neg');
        break;
      case 'arachnid':
        mods.glassCraftMult *= 1.12;
        mods.craftMult *= 1.07;
        mods.armyPowerMult *= 1.15;
        mods.winterPenaltyMult *= 1.35;
        pushFx('种族优点', '丝线巧手', '织物与玻璃 +12%，全局精工 +7%', 'pos');
        pushFx('种族优点', '耐心伏击', '军力 +15%', 'pos');
        pushFx('种族短板', '怕冷', '冬季减产额外加重', 'neg');
        break;
      case 'cetacean':
        mods.knowledgeMult *= 1.12;
        mods.tradeVolumeMult *= 1.24;
        mods.goldMult *= 1.12;
        mods.lumberMult *= 0.85;
        mods.stoneMult *= 0.85;
        pushFx('种族优点', '远距歌声', '深海铭典与博物学 +12%', 'pos');
        pushFx('种族优点', '大海为家', '洋流商路运量 +24%，珠贝税收 +12%', 'pos');
        pushFx('种族短板', '深海巨躯', '采割巨藻与采掘玄武岩 -15%', 'neg');
        break;
      case 'laminarian':
        mods.raidLossMult *= 0.70;
        mods.weatherPenaltyMult *= 0.70;
        mods.popGrowthMult *= 1.18;
        mods.tradeVolumeMult *= 0.85;
        pushFx('种族优点', '潮汐感知', '恶劣海况与袭扰损失 -30%', 'pos');
        pushFx('种族优点', '连成一片', '人口增长速度 +18%', 'pos');
        pushFx('种族短板', '扎根海底', '洋流商路运量 -15%', 'neg');
        break;
      case 'arborean':
        mods.capMult *= 1.14;
        mods.sappyStoneRate += 0.16;
        mods.knowledgeMult *= 1.12;
        mods.popGrowthMult *= 0.84;
        pushFx('种族优点', '根系连网', '全文明库容 +14%，根系稳定产出石料', 'pos');
        pushFx('种族优点', '活得极久', '知识科学产出 +12%', 'pos');
        pushFx('种族短板', '长得太慢', '人口增长速度 -16%', 'neg');
        break;
      case 'cactoid':
        mods.droughtFoodConsumeMult *= 0.65;
        mods.raidLossMult *= 0.70;
        mods.rainProdMult *= 0.85;
        pushFx('种族优点', '储水', '干旱天气口粮消耗 -35%', 'pos');
        pushFx('种族优点', '刺甲', '遭袭损失 -30%', 'pos');
        pushFx('种族短板', '怕涝', '降雨与骤雨天产出 -15%', 'neg');
        break;
      case 'dionaean':
        mods.armyPowerMult *= 1.20;
        mods.foodMult *= 1.12;
        mods.tradeVolumeMult *= 0.85;
        pushFx('种族优点', '电信号', '军力与守备 +20%', 'pos');
        pushFx('种族优点', '捕食补给', '全食源 +12%', 'pos');
        pushFx('种族短板', '扎根不动', '远途商路运量 -15%', 'neg');
        break;
      case 'lichenoid':
        mods.winterImmune = true;
        mods.droughtImmune = true;
        mods.stoneMult *= 1.15;
        mods.oreMult *= 1.12;
        mods.coalMult *= 1.10;
        mods.stoneToFoodBonus = true;
        mods.popGrowthMult *= 0.88;
        pushFx('种族优点', '耐寒耐旱', '冬季与旱情完全不减产', 'pos');
        pushFx('种族优点', '溶石成土', '采石 +15%、采矿 +12%，石工化岩肥土产粮', 'pos');
        pushFx('种族短板', '长得极慢', '人口增长速度 -12%', 'neg');
        break;
      case 'mycelial':
        mods.knowledgeMult *= 1.12;
        mods.allProdMult *= 1.03;
        mods.spoilageMult *= 0.70;
        mods.sunnyDayProdMult *= 0.85;
        pushFx('种族优点', '全身相连', '知识科学 +12%，全局协作 +3%', 'pos');
        pushFx('种族优点', '分解万物', '余粮腐败额外 -30%', 'pos');
        pushFx('种族短板', '见不得光', '晴朗盛夏产出 -15%（阴雨寒冬正常）', 'neg');
        break;
      case 'agaric':
        mods.popGrowthMult *= 1.24;
        mods.foodMult *= 1.12;
        mods.tradeVolumeMult *= 1.12;
        mods.knowledgeMult *= 0.88;
        pushFx('种族优点', '孢子云', '人口增长 +24%，商贸扩散 +12%', 'pos');
        pushFx('种族优点', '分解一切', '全食源 +12%', 'pos');
        pushFx('种族短板', '不耐久', '知识积累 -12%', 'neg');
        break;
    }

    // C. 6 大落脚地形
    const applyHabPenalty = !mods.terrainPenaltyImmune;
    switch (hab.id) {
      case 'valley':
        mods.farmMult *= 1.14;
        mods.buildCostMult *= 0.96;
        pushFx('落脚地形', hab.name, isAq ? '藻田产出 +14%，营建造价 -4%' : '农田粮产 +14%，工程造价 -4%', 'env');
        break;
      case 'coastal':
        mods.tradeVolumeMult *= 1.15;
        mods.oreMult *= 1.10;
        mods.foodMult *= 1.06;
        pushFx('落脚地形', hab.name, isAq ? '洋流商路 +15%、热泉矿脉 +10%、藻贝 +6%' : '水路商贸 +15%、沿岸矿脉 +10%、渔粮 +6%', 'env');
        break;
      case 'highland':
        mods.oreMult *= 1.14;
        mods.coalMult *= 1.12;
        mods.stoneMult *= 1.10;
        if (applyHabPenalty) mods.farmMult *= 0.90;
        pushFx('落脚地形', hab.name, `${isAq ? '热泉裂谷矿 +14%、硫碳 +12%、玄武 +10%' : '金属矿 +14%、煤炭 +12%、采石 +10%'}${applyHabPenalty ? (isAq ? '；藻产 -10%' : '；农产 -10%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'savanna':
        mods.armyPowerMult *= 1.14;
        mods.huntMult *= 1.14;
        mods.farmMult *= 1.08;
        if (applyHabPenalty) mods.lumberMult *= 0.85;
        pushFx('落脚地形', hab.name, `${isAq ? '军力与捕捞 +14%、藻产 +8%' : '军力与渔猎 +14%、农产 +8%'}${applyHabPenalty ? (isAq ? '；巨藻韧木 -15%' : '；建材 -15%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'taiga':
        mods.popGrowthMult *= 1.20;
        mods.lumberMult *= 1.12;
        mods.winterExtraCold = applyHabPenalty;
        pushFx('落脚地形', hab.name, isAq ? '人口增长 +20%、巨藻韧木 +12%（寒流偏长）' : '人口增长 +20%、建材 +12%（寒季偏长）', 'env');
        break;
      case 'desert':
        mods.stoneMult *= 1.16;
        mods.goldMult *= 1.08;
        mods.droughtChanceBonus += 0.25;
        if (applyHabPenalty) mods.lumberMult *= 0.82;
        pushFx('落脚地形', hab.name, `${isAq ? '采掘玄武 +16%、商税 +8%' : '采石 +16%、商税 +8%'}${applyHabPenalty ? (isAq ? '；巨藻稀疏 -18%' : '；建材稀疏 -18%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
    }

    // D. 史前早期印记
    if (imprintIds.includes('fluid_membrane')) {
      mods.allProdMult *= 1.03;
      mods.gatherClickMult *= 1.10;
      pushFx('史前印记', '柔软薄皮', '全文明产出 +3%，亲手采集 +10%', 'pos');
    }
    if (imprintIds.includes('silicate_wall')) {
      mods.capMult *= 1.10;
      mods.raidLossMult *= 0.85;
      pushFx('史前印记', '坚硬外壳', '全文明库容 +10%，遭袭损失 -15%', 'pos');
    }
    if (imprintIds.includes('chemosynthesis')) {
      mods.winterImmune = true;
      mods.stoneMult *= 1.06;
      mods.oreMult *= 1.08;
      mods.coalMult *= 1.08;
      pushFx('史前印记', '化能合成', isAq ? '寒流不减产，玄武 +6%、矿砂与硫碳 +8%' : '寒冬不减产，采石 +6%、金属矿与煤 +8%', 'pos');
    }
    if (imprintIds.includes('heterotrophy')) {
      mods.armyPowerMult *= 1.12;
      mods.huntMult *= 1.14;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '异养吞食', '军力 +12%、渔猎 +14%、亲手采集 +12%', 'pos');
    }

    // E. 史前历练
    if (crises.length > 0) {
      const mBonus = Math.min(4, crises.length * 2);
      mods.moraleBonus += mBonus;
      pushFx('史前历练', `熬过 ${crises.length} 场大危机`, `远古血脉的坚韧：基础士气 +${mBonus}%`, 'env');
    }

    return mods;
  }

  window.STARFIRE_CIV_DATA = {
    ERAS,
    ZONES,
    TECH_UNLOCKS_ZONE,
    BASE_RESOURCES,
    CRAFT_RESOURCES,
    JOBS,
    BUILDING_CATEGORIES,
    BUILDINGS,
    TECHS,
    WONDERS,
    GOVERNMENTS,
    NEIGHBORS,
    POWER_MODULES,
    BARTER_TRADES,
    SCOUT_MISSIONS,
    DOCTRINES,
    DILEMMA_EVENTS,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    SECONDS_PER_SEASON,
    SEASONS,
    WEATHERS,
    RAID_TEMPLATES,
    TECH_BY_ID,
    BUILDING_BY_ID,
    BUILDING_CAT_BY_ID,
    JOB_BY_ID,
    BASE_RES_BY_ID,
    CRAFT_RES_BY_ID,
    ZONE_BY_ID,
    GOV_BY_ID,
    NEIGHBOR_BY_ID,
    DOCTRINE_BY_ID,
    DILEMMA_BY_ID,
    POWER_MODULE_BY_ID,
    BARTER_BY_ID,
    SCOUT_BY_ID,
    getBuildingTier,
    getBuildingDisplay,
    getCraftDisplay,
    getJobDisplay,
    isZoneUnlocked,
    getZoneDisplayName,
    getZoneHint,
    getZoneUnlockInfo,
    getTribeProfile,
    getTechDisplay,
    getWonderDisplay,
    getGovDisplay,
    getNeighborDisplay,
    getDoctrineForkDisplay,
    getDoctrineChoiceDisplay,
    getDilemmaEventDisplay,
    getPowerModuleDisplay,
    computeTraitModifiers
  };
})();
