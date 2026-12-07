// 星火 · 第 2 时代（青铜时代 · 城邦与商路）核心数据表、特质修正引擎与族群风貌映射
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;

  // =========================================================================
  // 1. 区域定义（总览五区坐标与渐进解锁规则）
  // =========================================================================
  const ZONES = [
    {
      id: 'acropolis',
      defaultName: '城邦王庭',
      oceanName: '礁邦王庭',
      overviewPos: [208, 114],
      hotspotR: 35,
      hint: '城邦核心、王庭司库、集市、大书库、剧场神庙与奇观圣基',
      oceanHint: '深海城邦中枢、珠贝司库、暖流易货广场、铭典馆、潮汐圣殿与奇观基座'
    },
    {
      id: 'foundry',
      defaultName: '青铜铸坊',
      oceanName: '热泉铸造区',
      overviewPos: [98, 72],
      hotspotR: 32,
      hint: '青铜铸坊、大型砖窑、精纺织坊与双风箱高温炉',
      oceanHint: '深海青铜铸室、热泉压砖室、藻锦织造室与裂隙超压熔炉'
    },
    {
      id: 'farmland',
      defaultName: '灌溉良田',
      oceanName: '潮汐藻庄',
      overviewPos: [96, 166],
      hotspotR: 32,
      hint: '青铜犁灌溉庄园、砖砌粮仓与引水渠网',
      oceanHint: '铜刃翻培藻庄、承压保鲜仓与暖流导引渠网'
    },
    {
      id: 'frontier',
      defaultName: '铜锡矿堡',
      oceanName: '海岭矿堡',
      overviewPos: [320, 70],
      hotspotR: 32,
      hint: '铜锡矿井、青铜兵营、城邦砖墙与边塞巡防',
      oceanHint: '热泉铜锡矿口、礁甲军营、玄武礁壁与海岭警戒线'
    },
    {
      id: 'harbor',
      defaultName: '河港商栈',
      oceanName: '洋流商栈',
      overviewPos: [320, 166],
      hotspotR: 32,
      hint: '商船码头、城邦被动商路货栈与密探行会',
      oceanHint: '洋流货运商栈、深海被动商路转运台与暗流情报坊'
    }
  ];

  // 开局仅开放 acropolis（王庭）与 foundry（铸坊），其余随关键科技渐进解锁
  const ZONE_UNLOCK_RULES = {
    acropolis: {
      techId: null,
      wildLabel: '城邦王庭',
      oceanWildLabel: '礁邦王庭',
      wildHint: '初具雏形的青铜城邦中枢，筑屋立邦、兴建集市与书库',
      oceanWildHint: '初具雏形的深海礁邦中枢，营建礁宅、易货台与铭典馆'
    },
    foundry: {
      techId: null,
      wildLabel: '初期铸坊地',
      oceanWildLabel: '初期热泉铸区',
      wildHint: '临近水源与石场的工坊坡地，待寻得锡矿即可开炉铸铜',
      oceanWildHint: '紧邻海底热泉裂隙的礁坪，待探得锡砂即可开室铸铜'
    },
    farmland: {
      techId: 'bronze_plough',
      wildLabel: '待垦沃野 · 河谷荒坪',
      oceanWildLabel: '待垦礁坪 · 暖流浅滩',
      wildHint: '肥沃冲积平原，配备青铜犁具后即可大兴灌溉庄园',
      oceanWildHint: '光照与矿质丰沛的暖流礁坪，锻出铜刃耙具后即可开辟藻庄'
    },
    frontier: {
      techId: 'bronze_levy',
      wildLabel: '边塞荒岭 · 铜锡矿脉',
      oceanWildLabel: '海岭裂谷 · 铜锡矿带',
      wildHint: '富含铜锡矿脉的边境高地，编成青铜甲兵后即可筑堡采矿并通联邻邦',
      oceanWildHint: '蕴藏热泉铜锡的海岭裂谷，组建礁甲卫士后即可设堡采掘并通联邻邦'
    },
    harbor: {
      techId: 'river_wharf',
      wildLabel: '未建水湾 · 通商河岸',
      oceanWildLabel: '未建流口 · 洋流航道',
      wildHint: '通往周边城邦的宽阔水路，修筑商栈码头后即可开通远途商路',
      oceanWildHint: '连通周边礁邦的深海洋流干道，建成洋流商栈后即可开通远途商路'
    }
  };

  const TECH_UNLOCKS_ZONE = {
    bronze_plough: 'farmland',
    bronze_levy: 'frontier',
    river_wharf: 'harbor'
  };

  // =========================================================================
  // 2. 资源体系（7 基础 + 3 精炼/手工）
  // =========================================================================
  const BASE_RESOURCES = [
    {
      id: 'food',
      defaultName: '粮食',
      oceanName: '藻贝粮产',
      desc: '灌溉庄园收成与基础口粮，维系全邦人口与增长。',
      oceanDesc: '潮汐藻庄培育的巨藻与贝肉，维系全礁邦人口与增长。',
      color: '#15803d', barCls: 'bg-emerald-600', textCls: 'text-emerald-800',
      baseCap: 220, initialUnlocked: true, tradeable: true,
      marketBuy: 1.60, marketSell: 0.40, routeVol: 2.6
    },
    {
      id: 'lumber',
      defaultName: '木材',
      oceanName: '巨藻韧木',
      desc: '林区原木与燃料，用于熔铸青铜、造房造船与日常建设。',
      oceanDesc: '高密硬化巨藻茎柄，用于深海营建、商筏骨架与热泉导流配材。',
      color: '#92400e', barCls: 'bg-amber-700', textCls: 'text-amber-900',
      baseCap: 180, initialUnlocked: true, tradeable: true,
      marketBuy: 1.80, marketSell: 0.45, routeVol: 2.2
    },
    {
      id: 'stone',
      defaultName: '石料',
      oceanName: '玄武礁石',
      desc: '采石场开采的坚硬岩块，用于烧制砖石、城基与奇观地基。',
      oceanDesc: '深海玄武岩壁开采的厚重礁石，用于压制玄武砖、礁壁与神殿基座。',
      color: '#57534e', barCls: 'bg-stone-600', textCls: 'text-stone-700',
      baseCap: 170, initialUnlocked: true, tradeable: true,
      marketBuy: 2.20, marketSell: 0.55, routeVol: 1.9
    },
    {
      id: 'copper',
      defaultName: '铜矿',
      oceanName: '热泉铜矿',
      desc: '青铜合金的主料，产自矿井与矿工采掘，也可经商路进口。',
      oceanDesc: '海底热泉烟囱析出的富铜矿脉，深海青铜主料，也可经洋流商路进口。',
      color: '#0e7490', barCls: 'bg-cyan-700', textCls: 'text-cyan-800',
      baseCap: 110, initialUnlocked: true, tradeable: true,
      marketBuy: 3.60, marketSell: 0.90, routeVol: 1.25
    },
    {
      id: 'tin',
      defaultName: '锡矿',
      oceanName: '海岭锡砂',
      desc: '青铜时代关键新矿，与铜矿按比例熔合即可铸出坚韧青铜锭。',
      oceanDesc: '海底海岭沉积的稀有锡砂，与热泉铜矿合金铸压即可成型深海青铜锭。',
      color: '#475569', barCls: 'bg-slate-600', textCls: 'text-slate-700',
      baseCap: 90, initialUnlocked: false, tradeable: true,
      marketBuy: 4.40, marketSell: 1.10, routeVol: 0.95
    },
    {
      id: 'gold',
      defaultName: '金币国库',
      oceanName: '珠贝国库',
      desc: '城邦流通货币，源自税收、司库商贸与出口商路，用于采购、募兵与外交。',
      oceanDesc: '深海城邦通用珠贝币与金砂储备，源自税收、账官与洋流出口，用于采购、募兵与外交。',
      color: '#b45309', barCls: 'bg-amber-500', textCls: 'text-amber-800',
      baseCap: 240, initialUnlocked: false, tradeable: false
    },
    {
      id: 'knowledge',
      defaultName: '典籍知识',
      oceanName: '潮汐铭典',
      desc: '记录在泥板与书库中的法典、冶金与历算成果，受书库馆上限门控。',
      oceanDesc: '镌刻在玄武铭板与声波晶石中的潮汐法典、冶金与星算成果，受铭典馆上限门控。',
      color: '#0f766e', barCls: 'bg-teal-600', textCls: 'text-teal-800',
      baseCap: 110, initialUnlocked: false, tradeable: false
    }
  ];

  const CRAFT_RESOURCES = [
    {
      id: 'bronze',
      defaultName: '青铜锭',
      oceanName: '深海青铜锭',
      textCls: 'text-amber-900',
      unlockTech: 'bronze_smelting',
      workerJob: 'smelter',
      recipe: { copper: 10, tin: 6, lumber: 4 },
      desc: '由铜矿、锡矿与燃料在铸坊熔炼出的合金锭，兵甲、农具与奇观回廊之本。',
      oceanDesc: '在热泉裂隙铸室中将热泉铜矿、海岭锡砂与巨藻矿胶压铸出的耐蚀合金锭。'
    },
    {
      id: 'brick',
      defaultName: '烧制砖石',
      oceanName: '凝结玄武砖',
      textCls: 'text-rose-900',
      unlockTech: 'brick_firing',
      workerJob: 'artisan',
      recipe: { stone: 18, lumber: 4 },
      desc: '在砖窑中高温固化的规整硬砖，兴建城邦大厦、水渠、城墙与阶梯塔的核心建材。',
      oceanDesc: '在热泉高压舱内以玄武礁石与矿质灰浆高压凝结硬化的耐压厚砖，城邦巨构的核心建材。'
    },
    {
      id: 'linen',
      defaultName: '精纺织物',
      oceanName: '发光藻锦',
      textCls: 'text-indigo-900',
      unlockTech: 'loom_weaving',
      workerJob: 'artisan',
      recipe: { food: 22, lumber: 4 },
      desc: '由植物纤维精纺而成的细密织物，用于商船风帆、外交赠礼与城邦民生。',
      oceanDesc: '由柔韧发光海藻细丝密织而成的深海锦帛，用于洋流商囊、外交赠礼与圣殿帷幕。'
    }
  ];

  // =========================================================================
  // 3. 人口岗位（9 项，farmer 为默认 ★ 岗位）
  // =========================================================================
  const JOBS = [
    {
      id: 'farmer',
      defaultName: '农夫',
      oceanName: '藻农',
      uncapped: true,
      unlockTech: null,
      desc: '耕作灌溉庄园产出粮食（新族人默认补位岗位）。',
      oceanDesc: '照料潮汐藻庄培育巨藻与贝肉（新族人默认补位岗位）。'
    },
    {
      id: 'lumberjack',
      defaultName: '伐木工',
      oceanName: '割藻工',
      uncapped: true,
      unlockTech: null,
      desc: '采伐原木与柴薪，供给铸坊燃料、造船与建材。',
      oceanDesc: '挥舞铜刃收割巨藻韧木并捆扎送往铸室与工区。'
    },
    {
      id: 'miner',
      defaultName: '铜锡矿工',
      oceanName: '热泉采矿员',
      uncapped: true,
      unlockTech: null,
      desc: '开采石料与铜矿；研究寻锡探脉后同步采掘锡矿。',
      oceanDesc: '沿海底岩壁与热泉裂隙采掘玄武礁石、热泉铜矿与海岭锡砂。'
    },
    {
      id: 'smelter',
      defaultName: '铸铜师',
      oceanName: '合金铸师',
      uncapped: false,
      unlockTech: 'bronze_smelting',
      capBuildings: [{ id: 'bronze_foundry', per: 2 }, { id: 'high_furnace', per: 2 }],
      desc: '在青铜铸坊与高温炉消耗铜锡原材持续熔铸青铜锭。',
      oceanDesc: '在深海青铜铸室与超压熔炉中消耗铜锡矿砂持续铸压深海青铜锭。'
    },
    {
      id: 'artisan',
      defaultName: '砖纺工匠',
      oceanName: '礁锦工匠',
      uncapped: false,
      unlockTech: 'brick_firing',
      capBuildings: [{ id: 'brick_kiln', per: 2 }, { id: 'textile_hall', per: 2 }],
      desc: '在砖窑与精纺织坊消耗原料自动生产烧制砖石与精纺织物。',
      oceanDesc: '在热泉压砖室与藻锦织造室消耗原料自动生产凝结玄武砖与发光藻锦。'
    },
    {
      id: 'banker',
      defaultName: '司库税官',
      oceanName: '珠贝账官',
      uncapped: false,
      unlockTech: 'agora_market',
      capBuildings: [{ id: 'market_plaza', per: 1 }, { id: 'treasury_bank', per: 2 }],
      desc: '核算商税与国库出纳，每位使全邦税收 +8% 并自产金币（饥荒时失效）。',
      oceanDesc: '统筹珠贝账目与商税出纳，每位使全礁邦税收 +8% 并自产珠贝（缺粮时失效）。'
    },
    {
      id: 'scribe',
      defaultName: '书吏学者',
      oceanName: '铭典学者',
      uncapped: false,
      unlockTech: 'clay_tablets',
      capBuildings: [{ id: 'scribe_library', per: 2 }],
      desc: '在泥板书库整理法典、冶金与天文历算，稳定产出典籍知识。',
      oceanDesc: '在潮汐铭典馆镌刻法典、冶金与潮汐星算，稳定产出潮汐铭典。'
    },
    {
      id: 'entertainer',
      defaultName: '乐师伶人',
      oceanName: '声波乐师',
      uncapped: false,
      unlockTech: 'civic_theatre',
      capBuildings: [{ id: 'amphitheatre', per: 2 }],
      desc: '在露天剧场奏乐演剧，每位提供 +3% 士气（公民议事 +30%）。',
      oceanDesc: '在声波礼堂奏响深海和鸣，每位提供 +3% 士气（潮汐议事 +30%）。'
    },
    {
      id: 'soldier',
      defaultName: '青铜甲兵',
      oceanName: '礁甲卫士',
      uncapped: false,
      unlockTech: 'bronze_levy',
      capBuildings: [{ id: 'bronze_barracks', per: 3 }, { id: 'city_wall', per: 1 }],
      desc: '驻防城邦、击退来犯之敌，并执行周边城邦奇袭与围城纳贡。',
      oceanDesc: '驻守海岭矿堡、击退深海袭扰，并执行周边礁邦奇袭与围城纳贡。'
    }
  ];

  // =========================================================================
  // 4. 18 座可见建筑（Evolve 级陡峭指数涨价 1.25–1.48）
  // =========================================================================
  const BUILDINGS = [
    {
      id: 'mudbrick_house', phase: 1, zone: 'acropolis',
      defaultName: '夯砖民居', oceanName: '珊瑚民居',
      unlockTech: null, baseCost: { lumber: 34, stone: 28 }, costScale: 1.25,
      desc: '规整夯实的基础城邦民宅，每座提供 +3 人口上限。',
      oceanDesc: '用珊瑚石块与巨藻索加固的深海基础居室，每座提供 +3 人口上限。',
      effectShort: '+3 人口上限', oceanShort: '+3 人口上限'
    },
    {
      id: 'courtyard_villa', phase: 2, zone: 'acropolis',
      defaultName: '柱廊庭院', oceanName: '拱顶礁宅',
      unlockTech: 'stone_aqueduct', baseCost: { stone: 155, brick: 14, linen: 6, gold: 120 }, costScale: 1.30,
      desc: '引入活水与砖石柱廊的宽敞宅院，每座 +7 人口上限、+2% 士气，并缓解人口拥挤。',
      oceanDesc: '引入暖流循环与玄武拱顶的多室礁宅，每座 +7 人口上限、+2% 士气，并缓解拥挤。',
      effectShort: '+7 人口 · 士气 +2%', oceanShort: '+7 人口 · 士气 +2%'
    },
    {
      id: 'irrigated_estate', phase: 1, zone: 'farmland',
      defaultName: '灌溉庄园', oceanName: '潮汐藻庄',
      unlockTech: 'bronze_plough', baseCost: { lumber: 54, stone: 46, copper: 16 }, costScale: 1.32,
      desc: '配齐青铜犁与引水沟渠的高产庄园，每座令农夫产出 +12% 并附带 +0.2/秒保底粮产。',
      oceanDesc: '配齐铜刃翻耙与暖流渠槽的高产藻庄，每座令藻农产出 +12% 并附带 +0.2/秒保底藻贝。',
      effectShort: '农产 +12% · +0.2 粮/s', oceanShort: '藻产 +12% · +0.2 粮/s'
    },
    {
      id: 'silo_granary', phase: 1, zone: 'farmland',
      defaultName: '砖砌粮仓', oceanName: '承压保鲜仓',
      unlockTech: 'bronze_plough', baseCost: { stone: 72, lumber: 58, copper: 16 }, costScale: 1.32,
      desc: '通风防潮的大跨度砖砌圆仓，扩充粮食与建材上限并显著降低余粮腐败。',
      oceanDesc: '引冷流保鲜的承压玄武穹顶仓，扩充藻贝与礁石韧木上限并显著降低腐败损耗。',
      effectShort: '粮限 +340 · 木/石 +130 · 抗腐', oceanShort: '藻贝限 +340 · 韧木/礁石 +130 · 保鲜'
    },
    {
      id: 'copper_tin_mine', phase: 1, zone: 'frontier',
      defaultName: '铜锡矿井', oceanName: '热泉铜锡矿',
      unlockTech: 'tin_prospecting', baseCost: { lumber: 66, stone: 74, copper: 20 }, costScale: 1.38,
      desc: '深掘铜锡伴生矿脉，每座 +12% 矿工效率、附带铜 +0.3/s 与锡 +0.2/s，并扩充矿石上限。',
      oceanDesc: '顺着海底热泉与海岭裂隙布设采矿井口，每座 +12% 采矿效率、附带铜 +0.3/s 与锡砂 +0.2/s，并扩充矿石上限。',
      effectShort: '矿产 +12% · +0.3铜/+0.2锡/s · 矿限+120', oceanShort: '采矿 +12% · +0.3铜/+0.2锡/s · 矿限+120'
    },
    {
      id: 'bronze_foundry', phase: 1, zone: 'foundry',
      defaultName: '青铜铸坊', oceanName: '深海青铜铸室',
      unlockTech: 'bronze_smelting', baseCost: { stone: 92, lumber: 72, copper: 32, tin: 18 }, costScale: 1.36,
      fireRelated: true,
      desc: '专司配比铜锡、鼓风熔铸的金属工坊，每座 +2 铸铜师岗位、+12% 铸造提速（同步耗料），铜锡上限 +90/+80。',
      oceanDesc: '依托热泉高温裂隙运作的密闭铸室，每座 +2 合金铸师岗位、+12% 压铸提速（同步耗料），铜锡上限 +90/+80。',
      effectShort: '+2 铸铜师 · 铸速 +12% · 铜限+90/锡+80', oceanShort: '+2 合金铸师 · 铸速 +12% · 铜限+90/锡+80'
    },
    {
      id: 'brick_kiln', phase: 1, zone: 'foundry',
      defaultName: '大型砖窑', oceanName: '热泉压砖室',
      unlockTech: 'brick_firing', baseCost: { stone: 100, lumber: 78, bronze: 5 }, costScale: 1.35,
      fireRelated: true,
      desc: '成批烧制规整城建硬砖的拱顶大窑，每座 +2 砖纺工匠岗位、+12% 制砖提速、+120 石料上限。',
      oceanDesc: '利用热泉矿质高压凝结玄武硬砖的深海工室，每座 +2 礁锦工匠岗位、+12% 压砖提速、+120 礁石上限。',
      effectShort: '+2 工匠 · 制砖速 +12% · 石限+120', oceanShort: '+2 工匠 · 压砖速 +12% · 礁石限+120'
    },
    {
      id: 'textile_hall', phase: 2, zone: 'foundry',
      defaultName: '精纺织坊', oceanName: '藻锦织造室',
      unlockTech: 'loom_weaving', baseCost: { lumber: 125, brick: 10, bronze: 8, gold: 90 }, costScale: 1.34,
      desc: '架设大型踏板织机的城邦织坊，每座 +2 砖纺工匠岗位、+12% 织布提速、+2% 士气。',
      oceanDesc: '以巨藻柔丝编织发光藻锦的宽敞礁室，每座 +2 礁锦工匠岗位、+12% 织锦提速、+2% 士气。',
      effectShort: '+2 工匠 · 织速 +12% · 士气 +2%', oceanShort: '+2 工匠 · 织速 +12% · 士气 +2%'
    },
    {
      id: 'market_plaza', phase: 1, zone: 'acropolis',
      defaultName: '城邦集市', oceanName: '暖流易货广场',
      unlockTech: 'agora_market', baseCost: { lumber: 115, stone: 125, brick: 8, bronze: 6 }, costScale: 1.35,
      desc: '开放 4:1 金币集市买卖调剂余缺，每座 +1 司库税官岗位、+160 金币上限、+90 基础库容、+1.5% 全局产出。',
      oceanDesc: '开放 4:1 珠贝广场买卖调剂余缺，每座 +1 珠贝账官岗位、+160 珠贝上限、+90 基础库容、+1.5% 全局产出。',
      effectShort: '集市买卖 · +1税官 · 金+160/全限+90 · 全局+1.5%', oceanShort: '广场买卖 · +1账官 · 贝+160/全限+90 · 全局+1.5%'
    },
    {
      id: 'treasury_bank', phase: 2, zone: 'acropolis',
      defaultName: '城邦司库', oceanName: '珠贝司库',
      unlockTech: 'royal_vault', baseCost: { stone: 170, brick: 16, bronze: 12, gold: 140 }, costScale: 1.36,
      desc: '厚墙重锁的国库金殿，每座 +2 司库税官岗位、+380 金币上限、+4% 全邦税收。',
      oceanDesc: '厚重玄武岩拱门守护的珠贝金库，每座 +2 珠贝账官岗位、+380 珠贝上限、+4% 全邦税收。',
      effectShort: '+2 税官 · 金库 +380 · 税收 +4%', oceanShort: '+2 账官 · 珠贝限 +380 · 税收 +4%'
    },
    {
      id: 'harbor_wharf', phase: 2, zone: 'harbor',
      defaultName: '河港商栈', oceanName: '洋流商栈',
      unlockTech: 'river_wharf', baseCost: { lumber: 175, brick: 14, bronze: 12, gold: 150 }, costScale: 1.35,
      desc: '停泊商船与堆存货箱的通商码头，研究城邦商路后每座提供 +2 条被动商路、+180 金币与 +130 基础库容。',
      oceanDesc: '沿洋流干道设立的深海货运商栈，研究洋流商路后每座提供 +2 条被动商路、+180 珠贝与 +130 基础库容。',
      effectShort: '+2 被动商路 · 金限+180 · 全库容+130', oceanShort: '+2 被动商路 · 贝限+180 · 全库容+130'
    },
    {
      id: 'scribe_library', phase: 1, zone: 'acropolis',
      defaultName: '泥板书库', oceanName: '潮汐铭典馆',
      unlockTech: 'clay_tablets', baseCost: { stone: 88, lumber: 76, copper: 22 }, costScale: 1.26,
      desc: '典藏泥板档案与工艺图谱的书库，每座 +2 书吏学者岗位、+220 知识上限、+8% 知识产出。',
      oceanDesc: '珍藏玄武刻石与声波铭典的深海馆阁，每座 +2 铭典学者岗位、+220 铭典上限、+8% 铭典产出。',
      effectShort: '+2 学者 · 知识限 +220 · 知识 +8%', oceanShort: '+2 学者 · 铭典限 +220 · 铭典 +8%'
    },
    {
      id: 'amphitheatre', phase: 3, zone: 'acropolis',
      defaultName: '露天剧场', oceanName: '声波礼堂',
      unlockTech: 'civic_theatre', baseCost: { stone: 240, brick: 24, linen: 14, gold: 240 }, costScale: 1.45,
      desc: '阶梯环形城邦剧场，每座 +2 乐师岗位、+4% 士气、+2% 士气上限（公民议事下额外放大）。',
      oceanDesc: '天然共鸣弧壁构筑的深海声波礼堂，每座 +2 声波乐师岗位、+4% 士气、+2% 士气上限（潮汐议事下额外放大）。',
      effectShort: '+2 乐师 · 士气 +4% · 上限 +2%', oceanShort: '+2 乐师 · 士气 +4% · 上限 +2%'
    },
    {
      id: 'sun_temple', phase: 3, zone: 'acropolis',
      defaultName: '太阳神庙', oceanName: '潮汐圣殿',
      unlockTech: 'solar_priesthood', baseCost: { stone: 280, brick: 28, bronze: 22, gold: 320 }, costScale: 1.38,
      desc: '巍峨礼祭圣殿，每座提供 +2% 全局产出（神权政体下翻倍为 +4%）、+3% 士气与 +1% 士气上限。',
      oceanDesc: '铭刻月相与大潮圣徽的深海圣殿，每座提供 +2% 全局产出（神权政体下翻倍为 +4%）、+3% 士气与 +1% 士气上限。',
      effectShort: '全局 +2% (神权+4%) · 士气 +3%/上限 +1%', oceanShort: '全局 +2% (神权+4%) · 士气 +3%/上限 +1%'
    },
    {
      id: 'bronze_barracks', phase: 1, zone: 'frontier',
      defaultName: '青铜兵营', oceanName: '礁甲军营',
      unlockTech: 'bronze_levy', baseCost: { lumber: 95, stone: 100, bronze: 10, gold: 80 }, costScale: 1.44,
      desc: '演练青铜矛阵的常备军营，每座 +3 青铜甲兵岗位、+15% 全军战力并定期整训战备。',
      oceanDesc: '操练深海礁甲阵列的常备军营，每座 +3 礁甲卫士岗位、+15% 全军战力并定期整训战备。',
      effectShort: '+3 甲兵 · 军力 +15%', oceanShort: '+3 卫士 · 军力 +15%'
    },
    {
      id: 'city_wall', phase: 2, zone: 'frontier',
      defaultName: '城邦砖墙', oceanName: '玄武礁壁',
      unlockTech: 'city_fortification', baseCost: { stone: 185, brick: 22, bronze: 10 }, costScale: 1.42,
      desc: '高厚青砖护城墙与角楼，每座 +1 甲兵岗位、+28% 城防战力、袭扰损失 -18%。',
      oceanDesc: '互锁玄武巨石构筑的深海防护礁壁，每座 +1 卫士岗位、+28% 礁防战力、袭扰损失 -18%。',
      effectShort: '+1 甲兵 · 城防 +28% · 减损 18%', oceanShort: '+1 卫士 · 礁防 +28% · 减损 18%'
    },
    {
      id: 'spy_guild', phase: 2, zone: 'harbor',
      defaultName: '密探行会', oceanName: '暗流情报坊',
      unlockTech: 'diplomatic_spies', baseCost: { brick: 16, linen: 12, gold: 260, bronze: 10 }, costScale: 1.40,
      desc: '隐蔽在商栈区的情报据点，解锁对周边城邦派遣密探，每座降低密探开销 15% 并给予贸易折扣 +5%。',
      oceanDesc: '隐蔽在洋流商栈的情报据点，解锁对周边礁邦派遣暗流探子，每座降低探子开销 15% 并给予贸易折扣 +5%。',
      effectShort: '解锁派遣密探 · 密探省 15% · 商路省 5%', oceanShort: '解锁派遣探子 · 探子省 15% · 商路省 5%'
    },
    {
      id: 'high_furnace', phase: 4, zone: 'foundry',
      defaultName: '双风箱高温炉', oceanName: '裂隙超压熔炉',
      unlockTech: 'twin_bellows', baseCost: { stone: 1250, brick: 135, bronze: 115, copper: 620, tin: 380, gold: 1650 }, costScale: 1.48,
      fireRelated: true,
      desc: '双风箱联动的耐火高温竖炉，每座 +2 铸铜师、青铜与砖石加工提速 +20%、矿/知识上限 +180/+200，也是迈向铁器时代的必备工程！',
      oceanDesc: '双腔超压热泉裂隙熔炉，每座 +2 合金铸师、深海青铜与玄武砖加工提速 +20%、矿/铭典上限 +180/+200，也是迈向铁器时代的必备工程！',
      effectShort: '+2 铸师 · 铜砖提速 +20% · 铁器收官必备', oceanShort: '+2 铸师 · 铜砖提速 +20% · 铁器收官必备'
    }
  ];

  // =========================================================================
  // 5. 四幕 48 项科技树（v3 扩充 +10 项青铜创新，全项配备水下硬科幻变体）
  // =========================================================================
  const ACT_META = {
    land: [
      { tier: 1, title: '第一幕 · 青铜立邦', subtitle: '寻锡铸铜、泥板记事、青铜犁耕与城邦初立' },
      { tier: 2, title: '第二幕 · 商路与法典', subtitle: '立宪施政、税法司库、河港被动商路与外交密探' },
      { tier: 3, title: '第三幕 · 匠艺与礼乐', subtitle: '失蜡精铸、大书库剧场、远航战车与城邦同盟' },
      { tier: 4, title: '第四幕 · 太阳阶梯与铁器前夜', subtitle: '四阶青铜奇观、双风箱高温炉与块炼铁器黎明' }
    ],
    ocean: [
      { tier: 1, title: '第一幕 · 深海青铜立邦', subtitle: '海岭探锡、裂隙铸铜、刻石潮典与礁邦初立' },
      { tier: 2, title: '第二幕 · 洋流商路与法典', subtitle: '礁邦立宪、潮汐税律、洋流被动商路与暗流探子' },
      { tier: 3, title: '第三幕 · 精铸匠艺与声波礼乐', subtitle: '精密压铸、大铭殿礼堂、顺流航鳍与礁邦同盟' },
      { tier: 4, title: '第四幕 · 潮汐神殿与铁器前夜', subtitle: '四阶潮汐奇观、超压裂隙熔炉与熟铁黎明' }
    ]
  };

  const TECHS = [
    // ----- 第一幕 · 青铜立邦（10 项） -----
    {
      id: 'tin_prospecting', tier: 1, name: '寻锡探脉',
      prereqs: [], cost: { stone: 65, copper: 32, lumber: 55 },
      desc: '循着岩层矿脉寻获伴生锡石，解锁锡矿开采与铜锡矿井。',
      effectTag: '解锁「锡矿」与铜锡矿井 · 矿工同步采锡',
      goalHint: '攒足石料与铜矿研究「寻锡探脉」',
      ocean: {
        name: '海岭探锡',
        desc: '循着海底海岭裂隙辨认富锡砂脉，解锁海岭锡砂开采与热泉铜锡矿。',
        effectTag: '解锁「海岭锡砂」与热泉铜锡矿 · 采矿员同步采锡',
        goalHint: '攒足礁石与热泉铜矿研究「海岭探锡」'
      }
    },
    {
      id: 'bronze_smelting', tier: 1, name: '青铜熔铸',
      prereqs: ['tin_prospecting'], cost: { copper: 78, tin: 46, lumber: 95 },
      fireRelated: true,
      desc: '按九铜一锡古法配比入炉熔炼，正式铸出坚韧锐利的青铜锭！',
      effectTag: '解锁「青铜锭」、青铜铸坊与铸铜师岗位',
      goalHint: '研究「青铜熔铸」开启青铜冶炼',
      ocean: {
        name: '深海青铜铸造',
        desc: '在封闭热泉裂隙腔内将热泉铜矿与海岭锡砂高温压铸，成型耐蚀深海青铜锭！',
        effectTag: '解锁「深海青铜锭」、深海青铜铸室与合金铸师岗位',
        goalHint: '研究「深海青铜铸造」开启合金冶炼'
      }
    },
    {
      id: 'alloy_hardening', tier: 1, name: '冷锻淬硬',
      prereqs: ['bronze_smelting', 'clay_tablets'], cost: { copper: 115, tin: 68, bronze: 6, knowledge: 75 },
      desc: '反复冷锻捶打令青铜刃口致密坚韧，矿镐与斧具更耐久趁手。',
      effectTag: '铜锡与石料采掘 +10% · 青铜锭成品率 +4%',
      goalHint: '研究「冷锻淬硬」提升采掘与青铜成品率',
      ocean: {
        name: '寒流冷锻',
        desc: '借深海冷流急淬与玄武重锤反复锻压合金，令深海青铜刃具致密耐蚀。',
        effectTag: '热泉采矿与采礁 +10% · 深海青铜成品率 +4%',
        goalHint: '研究「寒流冷锻」提升采掘与深海青铜成品率'
      }
    },
    {
      id: 'clay_tablets', tier: 1, name: '泥板记事',
      prereqs: ['tin_prospecting'], cost: { stone: 95, lumber: 85, food: 100 },
      desc: '用芦苇笔在湿泥板上压刻楔形契约与账册，开启城邦典籍传承。',
      effectTag: '解锁「典籍知识」、泥板书库与书吏学者（+0.46/s）',
      goalHint: '研究「泥板记事」开启典籍知识与书库',
      ocean: {
        name: '刻石潮典',
        desc: '用锋利铜凿在玄武岩片上镌刻潮汐契约与铭典，开启深海典籍传承。',
        effectTag: '解锁「潮汐铭典」、潮汐铭典馆与铭典学者（+0.46/s）',
        goalHint: '研究「刻石潮典」开启潮汐铭典与铭典馆'
      }
    },
    {
      id: 'bronze_plough', tier: 1, name: '青铜犁耕',
      prereqs: ['bronze_smelting'], cost: { food: 140, lumber: 120, bronze: 5 },
      desc: '铸出锋利青铜犁铧深翻沃土，开辟灌溉良田并兴建砖砌粮仓。',
      effectTag: '开辟灌溉良田 · 解锁灌溉庄园与粮仓 · 农夫 +25% · 伐木 +18%',
      goalHint: '研究「青铜犁耕」开辟良田并稳住粮产',
      ocean: {
        name: '铜刃翻藻',
        desc: '铸出耐蚀深海青铜翻耙深耕富矿礁坪，开辟潮汐藻庄并兴建保鲜仓。',
        effectTag: '开辟潮汐藻庄 · 解锁潮汐藻庄与保鲜仓 · 藻农 +25% · 割藻 +18%',
        goalHint: '研究「铜刃翻藻」开辟藻庄并稳住粮产'
      }
    },
    {
      id: 'granary_accounting', tier: 1, name: '仓廪刻筹',
      prereqs: ['bronze_plough', 'clay_tablets'], cost: { food: 185, stone: 130, knowledge: 110 },
      desc: '以刻筹泥签清点每座粮仓收支与防潮轮换，减少鼠耗霉变并扩容粮仓。',
      effectTag: '余粮腐败 -20% · 砖砌粮仓库容 +15%',
      goalHint: '研究「仓廪刻筹」降低余粮腐败并扩充粮仓',
      ocean: {
        name: '潮仓铭账',
        desc: '以玄武筹片登记承压保鲜仓冷流轮换批次，大幅压低藻贝损耗并扩容。',
        effectTag: '藻贝损耗 -20% · 承压保鲜仓库容 +15%',
        goalHint: '研究「潮仓铭账」降低藻贝损耗并扩充保鲜仓'
      }
    },
    {
      id: 'brick_firing', tier: 1, name: '窑砖砌建',
      prereqs: ['bronze_smelting', 'clay_tablets'], cost: { stone: 145, lumber: 125, knowledge: 65, bronze: 6 },
      fireRelated: true,
      desc: '用统一模具成型并入窑烧结规整硬砖，让城邦大兴土木。',
      effectTag: '解锁「烧制砖石」、大型砖窑与砖纺工匠岗位',
      goalHint: '研究「窑砖砌建」解锁砖石与工匠',
      ocean: {
        name: '热泉压砖',
        desc: '用统一石模将玄武岩粉与热泉矿质高压凝结成规整硬砖，支撑深海城建。',
        effectTag: '解锁「凝结玄武砖」、热泉压砖室与礁锦工匠岗位',
        goalHint: '研究「热泉压砖」解锁玄武砖与工匠'
      }
    },
    {
      id: 'coinage', tier: 1, name: '铸币通货',
      prereqs: ['clay_tablets'], cost: { copper: 95, tin: 58, knowledge: 85 },
      desc: '铸造带城邦印记的标准化金属货币，告别笨重易物、开启国库时代。',
      effectTag: '解锁「金币国库」 · 城邦商贸自产金币 +0.15/s',
      goalHint: '研究「铸币通货」启用城邦国库货币',
      ocean: {
        name: '珠贝铸币',
        desc: '镶嵌铜环印记的标准化深海珠贝通货，告别繁琐易货、开启珠贝国库时代。',
        effectTag: '解锁「珠贝国库」 · 礁邦商贸自产珠贝 +0.15/s',
        goalHint: '研究「珠贝铸币」启用深海珠贝国库'
      }
    },
    {
      id: 'bronze_levy', tier: 1, name: '青铜征兵',
      prereqs: ['bronze_smelting'], cost: { food: 165, lumber: 135, bronze: 8, knowledge: 80 },
      desc: '为城邦勇士配发青铜矛盾、编练常备军阵，开辟边塞矿堡并通联周边三大城邦！',
      effectTag: '开辟铜锡矿堡 · 解锁青铜兵营、甲兵与周边三城邦外交',
      goalHint: '研究「青铜征兵」开辟边塞与邻邦外交',
      ocean: {
        name: '礁甲征召',
        desc: '为礁邦勇士配发深海青铜长戟与硬甲，开辟海岭矿堡并通联周边三大礁邦！',
        effectTag: '开辟海岭矿堡 · 解锁礁甲军营、卫士与周边三礁邦外交',
        goalHint: '研究「礁甲征召」开辟海岭矿堡与邻邦外交'
      }
    },
    {
      id: 'agora_market', tier: 1, name: '城邦集市',
      prereqs: ['coinage', 'brick_firing'], cost: { lumber: 155, stone: 150, brick: 6, knowledge: 145 },
      desc: '在城邦中心开辟公共集市广场，用金币随时调剂紧缺资源并任用司库税官。',
      effectTag: '解锁城邦集市（4:1 买卖）与司库税官岗位',
      goalHint: '研究「城邦集市」开启集市交易与税官',
      ocean: {
        name: '暖流易货场',
        desc: '在暖流交汇处开辟礁邦公共易货广场，用珠贝随时调剂紧缺资源并任用账官。',
        effectTag: '解锁暖流易货广场（4:1 买卖）与珠贝账官岗位',
        goalHint: '研究「暖流易货场」开启广场交易与账官'
      }
    },

    // ----- 第二幕 · 商路与法典（13 项） -----
    {
      id: 'city_charter', tier: 2, name: '城邦宪章',
      prereqs: ['agora_market', 'clay_tablets'], cost: { stone: 220, brick: 10, knowledge: 210, gold: 130 },
      desc: '颁布首部城邦根本宪章，终结人口增长带来的松散部族混乱，确立城邦政体！',
      effectTag: '解锁四大城邦政体（王权/议事/寡头/神权）· 消除混乱减产',
      goalHint: '研究「城邦宪章」确立城邦政体',
      ocean: {
        name: '礁邦宪章',
        desc: '镌刻首部深海礁邦宪章，终结松散礁群的治理混乱，确立礁邦政体！',
        effectTag: '解锁四大礁邦政体（专制/议事/寡头/神权）· 消除混乱减产',
        goalHint: '研究「礁邦宪章」确立礁邦政体'
      }
    },
    {
      id: 'tax_law', tier: 2, name: '什一税法',
      prereqs: ['city_charter'], cost: { brick: 14, bronze: 10, knowledge: 260, gold: 175 },
      desc: '制定透明可调的城邦税率制度，低税惠民抬升士气上限，高税充盈国库。',
      effectTag: '开启 0%–40% 税率调节滑块 · 人口持续贡献国库税收',
      goalHint: '研究「什一税法」开启税率调节与税收',
      ocean: {
        name: '潮汐税律',
        desc: '制定随大潮周期结算的透明税律，低税惠民抬升士气上限，高税充盈珠贝国库。',
        effectTag: '开启 0%–40% 税率调节滑块 · 人口持续贡献珠贝税收',
        goalHint: '研究「潮汐税律」开启税率调节与税收'
      }
    },
    {
      id: 'royal_vault', tier: 2, name: '城邦国库',
      prereqs: ['tax_law'], cost: { stone: 310, brick: 18, bronze: 16, knowledge: 410, gold: 320 },
      desc: '筑起石拱金库并设立专职司库官署，大幅抬高国库容量与收税效率。',
      effectTag: '解锁城邦司库（+2 税官 · +380 金限）· 金币上限 +15%',
      goalHint: '研究「城邦国库」兴建司库扩充金库',
      ocean: {
        name: '珠贝司库',
        desc: '开凿重型玄武拱门金库并设立专职账官署，大幅抬高珠贝容量与收税效率。',
        effectTag: '解锁珠贝司库（+2 账官 · +380 贝限）· 珠贝上限 +15%',
        goalHint: '研究「珠贝司库」兴建司库扩充珠贝库容'
      }
    },
    {
      id: 'river_wharf', tier: 2, name: '河港商栈',
      prereqs: ['agora_market', 'bronze_plough'], cost: { lumber: 260, stone: 245, brick: 12, knowledge: 280, gold: 230 },
      desc: '沿通航河湾修建石砌码头与货栈，开辟河港商栈区并迎来八方商船。',
      effectTag: '开辟河港商栈 · 解锁河港商栈建筑',
      goalHint: '研究「河港商栈」开辟港口区与码头',
      ocean: {
        name: '洋流商栈',
        desc: '沿深海主洋流干道修筑玄武系泊平台与货栈，开辟洋流商栈区。',
        effectTag: '开辟洋流商栈 · 解锁洋流商栈建筑',
        goalHint: '研究「洋流商栈」开辟洋流商区'
      }
    },
    {
      id: 'trade_routes', tier: 2, name: '城邦商路',
      prereqs: ['river_wharf', 'tax_law'], cost: { lumber: 330, brick: 20, bronze: 18, knowledge: 480, gold: 430 },
      desc: '与周边城邦签订长期定班货船协定，自动出口富余粮木、按秒进口紧缺铜锡！',
      effectTag: '开启「被动城邦商路」（每座商栈 +2 进口/出口航线）',
      goalHint: '研究「城邦商路」开通自动进出口贸易',
      ocean: {
        name: '深海洋流商路',
        desc: '与周边礁邦签订定班洋流货运协定，自动出口富余藻木、按秒进口紧缺铜锡！',
        effectTag: '开启「被动洋流商路」（每座商栈 +2 进口/出口航线）',
        goalHint: '研究「深海洋流商路」开通自动进出口贸易'
      }
    },
    {
      id: 'hieroglyph_archive', tier: 2, name: '象形典籍库',
      prereqs: ['clay_tablets', 'city_charter'], cost: { stone: 285, brick: 16, knowledge: 360, gold: 270 },
      desc: '分门别类编目冶金、历法与地志典籍，拓展书库知识容量与研究效率。',
      effectTag: '典籍知识上限 +18% · 书吏学者产出 +15%',
      goalHint: '研究「象形典籍库」扩大知识上限',
      ocean: {
        name: '光纹铭典库',
        desc: '以声波编码与刻石编目分类整理深海典籍，拓展铭典馆容量与研究效率。',
        effectTag: '潮汐铭典上限 +18% · 铭典学者产出 +15%',
        goalHint: '研究「光纹铭典库」扩大铭典上限'
      }
    },
    {
      id: 'loom_weaving', tier: 2, name: '精纺织机',
      prereqs: ['bronze_plough', 'brick_firing'], cost: { food: 340, lumber: 235, bronze: 12, knowledge: 290 },
      desc: '改进制式木框织机将作物韧丝纺成轻韧细布，满足服饰、商帆与邦交礼赠需求。',
      effectTag: '解锁「精纺织物」与精纺织坊 · 城邦士气 +3%',
      goalHint: '研究「精纺织机」生产精纺织物用于商盟与远航',
      ocean: {
        name: '藻锦织艺',
        desc: '研制骨梭织架将发光海藻韧丝编织为细密藻锦，满足商囊、礼赠与民生需求。',
        effectTag: '解锁「发光藻锦」与藻锦织造室 · 礁邦士气 +3%',
        goalHint: '研究「藻锦织艺」生产发光藻锦用于商盟与航运'
      }
    },
    {
      id: 'stone_aqueduct', tier: 2, name: '石砌引水渠',
      prereqs: ['bronze_plough', 'brick_firing'], cost: { stone: 380, brick: 24, bronze: 18, knowledge: 530, gold: 410 },
      desc: '修筑高架拱券引水渠将清泉直引城邦庭院与万亩庄园，人口容纳再上台阶。',
      effectTag: '解锁柱廊庭院（+7 人口）· 庄园粮产 +25% 且抗旱',
      goalHint: '研究「石砌引水渠」解锁二阶住房并增产粮食',
      ocean: {
        name: '暖流导引渠',
        desc: '开凿玄武拱形导流槽将富营养暖流引入礁宅与万顷藻庄，大幅扩容人口。',
        effectTag: '解锁拱顶礁宅（+7 人口）· 藻庄产出 +25% 且抗贫营养',
        goalHint: '研究「暖流导引渠」解锁二阶礁宅并增产藻贝'
      }
    },
    {
      id: 'city_fortification', tier: 2, name: '城墙防务',
      prereqs: ['bronze_levy', 'brick_firing'], cost: { stone: 420, brick: 26, bronze: 20, knowledge: 570, gold: 430 },
      desc: '绕城修筑高厚砖石城墙与敌台，大幅增强城防并加固全城物资库房。',
      effectTag: '解锁城邦砖墙 · 守城战力 +15% · 物资库容 +12%',
      goalHint: '研究「城墙防务」修筑城墙巩固边防',
      ocean: {
        name: '玄武礁壁防务',
        desc: '绕礁邦筑起互锁玄武防护礁壁与声呐哨台，大幅增强礁防并加固全邦储窖。',
        effectTag: '解锁玄武礁壁 · 守礁战力 +15% · 物资库容 +12%',
        goalHint: '研究「玄武礁壁防务」修筑礁壁巩固海防'
      }
    },
    {
      id: 'diplomatic_spies', tier: 2, name: '外交密探',
      prereqs: ['bronze_levy', 'river_wharf'], cost: { linen: 14, bronze: 22, knowledge: 670, gold: 520 },
      desc: '在商队掩护下组建精干密探网，提前探明邻邦兵力弱点、缓和敌意并压低商盟筹码。',
      effectTag: '解锁密探行会与「派遣密探」外交行动',
      goalHint: '研究「外交密探」刺探周边三城邦情报',
      ocean: {
        name: '暗流探子',
        desc: '借洋流商队掩护组建暗流情报网，探明邻近礁邦兵力弱点、缓和敌意并促成商盟。',
        effectTag: '解锁暗流情报坊与「派遣探子」外交行动',
        goalHint: '研究「暗流探子」刺探周边三礁邦情报'
      }
    },
    {
      id: 'standard_coinage', tier: 2, name: '统铸青铜币',
      prereqs: ['coinage', 'tax_law'], cost: { copper: 230, tin: 140, bronze: 14, knowledge: 340, gold: 240 },
      desc: '统一含铜成色与城邦印模铸币，杜绝私铸贬值，提升司库税官核算效率。',
      effectTag: '全邦税收 +8% · 司库税官自产金币 +25%',
      goalHint: '研究「统铸青铜币」扩大税基与司库产出',
      ocean: {
        name: '铭印珠贝币',
        desc: '统一铜环徽记与成色核验深海通货，杜绝劣贝混杂，提升账官出纳效率。',
        effectTag: '全礁邦税收 +8% · 珠贝账官自产珠贝 +25%',
        goalHint: '研究「铭印珠贝币」扩大税基与账官产出'
      }
    },
    {
      id: 'river_dredging', tier: 2, name: '河道疏浚',
      prereqs: ['river_wharf', 'stone_aqueduct'], cost: { stone: 390, brick: 22, bronze: 16, knowledge: 560, gold: 440 },
      desc: '清淤加深城邦主河道与支流泊位，让重载商船顺流抵港并惠及沿岸庄园。',
      effectTag: '被动商路运量 +12% · 灌溉庄园粮产 +10%',
      goalHint: '研究「河道疏浚」强化水运与灌溉粮产',
      ocean: {
        name: '洋流清礁',
        desc: '凿除航道碎礁并导正暖流支道，让重载洋流商舟畅行无阻并润泽藻庄。',
        effectTag: '被动商路运量 +12% · 潮汐藻庄产出 +10%',
        goalHint: '研究「洋流清礁」强化洋流运力与藻庄产出'
      }
    },
    {
      id: 'diplomatic_envoys', tier: 2, name: '邦交使节团',
      prereqs: ['city_charter', 'diplomatic_spies'], cost: { linen: 18, bronze: 20, knowledge: 640, gold: 490 },
      desc: '派驻持青铜符节的常设外交使团，降低与邻邦缔结商盟花费并缩短外交休整。',
      effectTag: '邻邦结盟花费 -12% · 外交冷却 -20%',
      goalHint: '研究「邦交使节团」压低结盟门槛',
      ocean: {
        name: '深海使节团',
        desc: '派驻持声波符节的常设礁邦使团，降低与邻礁缔结商盟花费并缩短外交休整。',
        effectTag: '邻礁结盟花费 -12% · 外交冷却 -20%',
        goalHint: '研究「深海使节团」压低结盟门槛'
      }
    },

    // ----- 第三幕 · 匠艺与礼乐（13 项） -----
    {
      id: 'lost_wax_casting', tier: 3, name: '失蜡铸铜',
      prereqs: ['bronze_smelting', 'loom_weaving', 'hieroglyph_archive'],
      cost: { copper: 360, tin: 225, bronze: 30, knowledge: 740, gold: 610 },
      fireRelated: true,
      desc: '以蜂蜡塑模包泥浇铸，一次成型复杂精密青铜器皿，减少铜液损耗并提速铸造。',
      effectTag: '青铜锭熔铸效率 +12% · 铸坊作业提速 +15%',
      goalHint: '研究「失蜡铸铜」提升青铜铸造效率与速度',
      ocean: {
        name: '精密压铸',
        desc: '以珊瑚蜡膜配合玄武精模浇铸复杂深海青铜构件，提高合金成品率并提速压铸。',
        effectTag: '深海青铜锭效率 +12% · 铸室作业提速 +15%',
        goalHint: '研究「精密压铸」提升深海青铜效率与速度'
      }
    },
    {
      id: 'grand_library', tier: 3, name: '大书库馆',
      prereqs: ['hieroglyph_archive', 'stone_aqueduct'],
      cost: { stone: 560, brick: 40, linen: 22, knowledge: 860, gold: 780 },
      desc: '兴建多层列柱大书库馆汇集天下典籍，令每座书库的知识上限跃升至 1.35 倍！',
      effectTag: '泥板书库知识上限 ×1.35 · 典籍知识产出 +18%',
      goalHint: '研究「大书库馆」突破后期知识上限门槛',
      ocean: {
        name: '深海大铭殿',
        desc: '扩建多层玄武列柱大铭殿汇集八方潮典，令每座铭典馆的容量跃升至 1.35 倍！',
        effectTag: '潮汐铭典馆容量 ×1.35 · 潮汐铭典产出 +18%',
        goalHint: '研究「深海大铭殿」突破后期铭典上限门槛'
      }
    },
    {
      id: 'civic_theatre', tier: 3, name: '城邦剧场',
      prereqs: ['city_charter', 'loom_weaving'],
      cost: { stone: 510, brick: 36, linen: 22, knowledge: 810, gold: 690 },
      desc: '修建半圆形露天剧场举办悲喜剧与史诗吟诵，缓解高税率与人口增长的士气压力。',
      effectTag: '解锁露天剧场与乐师伶人岗位 · 城邦士气 +2%',
      goalHint: '研究「城邦剧场」兴建剧场拉升士气上限',
      ocean: {
        name: '声波剧场',
        desc: '雕琢深海共鸣声波礼堂奏响族群史诗和鸣，缓解高税与人口增长的士气压力。',
        effectTag: '解锁声波礼堂与声波乐师岗位 · 礁邦士气 +2%',
        goalHint: '研究「声波剧场」兴建声波礼堂拉升士气上限'
      }
    },
    {
      id: 'sailing_rig', tier: 3, name: '远航风帆',
      prereqs: ['trade_routes', 'loom_weaving'],
      cost: { lumber: 580, linen: 32, bronze: 34, knowledge: 980, gold: 880 },
      desc: '为商船换装精纺麻帆与青铜滑轮，单条商路运量提升并额外增辟航线！',
      effectTag: '商路运量 +25% · 进口价 -10% · 额外 +1 被动商路',
      goalHint: '研究「远航风帆」壮大城邦进出口贸易',
      ocean: {
        name: '顺流航鳍',
        desc: '为深海货运舟换装发光藻锦导流航鳍与青铜平衡舵，单条洋流商路运量提升！',
        effectTag: '商路运量 +25% · 进口价 -10% · 额外 +1 被动商路',
        goalHint: '研究「顺流航鳍」壮大深海进出口贸易'
      }
    },
    {
      id: 'bronze_chariots', tier: 3, name: '青铜战车',
      prereqs: ['city_fortification', 'lost_wax_casting'],
      cost: { lumber: 610, bronze: 46, linen: 28, knowledge: 1080, gold: 940 },
      desc: '以青铜轴套与轻轮打造迅猛战车军团，压制周边强邦、奇袭与围城所向披靡！',
      effectTag: '青铜军团战力 +35% · 奇袭掠夺战利品 +20%',
      goalHint: '研究「青铜战车」壮大军团征伐纳贡',
      ocean: {
        name: '激流礁甲队',
        desc: '以流线深海青铜护甲与喷流推进器武装精锐卫队，奇袭与围城纳贡所向披靡！',
        effectTag: '礁甲军团战力 +35% · 奇袭掠夺战利品 +20%',
        goalHint: '研究「激流礁甲队」壮大军团征伐纳贡'
      }
    },
    {
      id: 'standard_weights', tier: 3, name: '统一度量衡',
      prereqs: ['royal_vault', 'trade_routes'],
      cost: { bronze: 42, brick: 44, knowledge: 1220, gold: 1080 },
      desc: '铸造标准青铜权衡砝码通行全邦，税收与商贸结算分毫不差，全仓库规整扩容。',
      effectTag: '税收 +12% · 集市商路优惠 +10% · 物资库容 +15%',
      goalHint: '研究「统一度量衡」放大税收与库容',
      ocean: {
        name: '统一潮衡',
        desc: '铸造标准深海青铜比重砝码通行全礁邦，珠贝税收与洋流结算分毫不差，全仓扩容。',
        effectTag: '税收 +12% · 广场商路优惠 +10% · 物资库容 +15%',
        goalHint: '研究「统一潮衡」放大税收与库容'
      }
    },
    {
      id: 'solar_priesthood', tier: 3, name: '太阳祭司团',
      prereqs: ['civic_theatre', 'hieroglyph_archive'],
      cost: { stone: 700, brick: 50, bronze: 44, linen: 34, knowledge: 1320, gold: 1180 },
      desc: '兴建巍峨太阳神庙凝聚全邦信仰，并筹备跨越时代的宏伟青铜奇观蓝图。',
      effectTag: '解锁太阳神庙（每座全局 +2%，神权 +4%）',
      goalHint: '研究「太阳祭司团」解锁神庙与奇观前置',
      ocean: {
        name: '潮汐圣殿团',
        desc: '兴建深海潮汐圣殿凝聚全礁邦共识，并筹备跨越时代的宏伟深海青铜奇观蓝图。',
        effectTag: '解锁潮汐圣殿（每座全局 +2%，神权 +4%）',
        goalHint: '研究「潮汐圣殿团」解锁圣殿与奇观前置'
      }
    },
    {
      id: 'lime_mortar', tier: 3, name: '石灰砂浆',
      prereqs: ['stone_aqueduct', 'city_fortification'],
      cost: { stone: 800, brick: 56, bronze: 44, knowledge: 1440, gold: 1150 },
      desc: '煅烧石灰调配强韧建筑灰浆，让巨型砖石高塔牢不可破、建筑涨价略微放缓。',
      effectTag: '砖石效率 +12% · 全建筑涨价 -0.01 · 物资库容 +12%',
      goalHint: '研究「石灰砂浆」为巨构奇观夯实建材工艺',
      ocean: {
        name: '矿质灰浆',
        desc: '以海底热泉沉淀矿粉调配水下自凝灰浆，让深海玄武巨构牢不可破、涨价放缓。',
        effectTag: '玄武砖效率 +12% · 全建筑涨价 -0.01 · 物资库容 +12%',
        goalHint: '研究「矿质灰浆」为深海巨构夯实建材工艺'
      }
    },
    {
      id: 'guild_apprentices', tier: 3, name: '行会学徒制',
      prereqs: ['lost_wax_casting', 'standard_weights'],
      cost: { bronze: 56, brick: 54, linen: 40, knowledge: 1560, gold: 1320 },
      desc: '将铸铜、砌砖与精纺匠师编入城邦行会带徒授艺，提高全部工坊成品转化率。',
      effectTag: '全精炼/手工成品转化效率 +10%',
      goalHint: '研究「行会学徒制」提升青铜、砖石与织物成品率',
      ocean: {
        name: '匠师传承制',
        desc: '将合金铸师、压砖师与藻锦工匠编入深海行会带徒授艺，提高全工室成品转化率。',
        effectTag: '全精炼/手工成品转化效率 +10%',
        goalHint: '研究「匠师传承制」提升深海青铜、玄武砖与藻锦成品率'
      }
    },
    {
      id: 'city_league', tier: 3, name: '城邦同盟',
      prereqs: ['diplomatic_spies', 'solar_priesthood', 'standard_weights'],
      cost: { bronze: 62, linen: 48, knowledge: 1720, gold: 1500 },
      desc: '以城邦霸主之尊订立区域同盟宪约，放大盟邦与附庸协同红利并振奋全邦百业！',
      effectTag: '盟邦/附庸协同全局 +2% · 全邦全局产出 +4%',
      goalHint: '研究「城邦同盟」最大化周边外交红利',
      ocean: {
        name: '深海礁邦同盟',
        desc: '以深海盟主之尊订立洋流同盟宪约，放大盟邦与附庸协同红利并振奋全礁邦百业！',
        effectTag: '盟邦/附庸协同全局 +2% · 全礁邦全局产出 +4%',
        goalHint: '研究「深海礁邦同盟」最大化周边外交红利'
      }
    },
    {
      id: 'civic_festivals', tier: 3, name: '岁时大典',
      prereqs: ['civic_theatre'],
      cost: { food: 680, linen: 26, knowledge: 880, gold: 740 },
      desc: '将春秋祭祀与城邦礼乐庆典制度化，延长庆典持续时长并节省筹办耗费。',
      effectTag: '庆典持续 +15 秒 · 庆典耗费 -20% · 士气上限 +2%',
      goalHint: '研究「岁时大典」延长庆典并抬高士气上限',
      ocean: {
        name: '大潮和鸣祭',
        desc: '将大潮声波合奏与礁邦庆典制度化，延长和鸣庆典时长并节省筹办耗费。',
        effectTag: '庆典持续 +15 秒 · 庆典耗费 -20% · 士气上限 +2%',
        goalHint: '研究「大潮和鸣祭」延长庆典并抬高士气上限'
      }
    },
    {
      id: 'gilded_frescoes', tier: 3, name: '彩釉壁画',
      prereqs: ['civic_theatre', 'lime_mortar'],
      cost: { stone: 760, brick: 48, linen: 32, knowledge: 1180, gold: 980 },
      desc: '以矿物青金与赭石在庭院、书库与神庙绘制宏丽湿壁画，全城风雅大盛。',
      effectTag: '基础士气 +4% · 柱廊庭院与剧场士气效果 +25%',
      goalHint: '研究「彩釉壁画」提升民居与剧场士气表现',
      ocean: {
        name: '辉光礁雕',
        desc: '以荧光矿晶与深海青铜镶片雕饰拱顶礁宅与大铭殿，令深海礁邦华美璀璨。',
        effectTag: '基础士气 +4% · 拱顶礁宅与声波礼堂士气效果 +25%',
        goalHint: '研究「辉光礁雕」提升礁宅与礼堂士气表现'
      }
    },
    {
      id: 'siege_engineering', tier: 3, name: '攻城器械',
      prereqs: ['bronze_chariots', 'city_fortification'],
      cost: { lumber: 720, bronze: 54, brick: 46, knowledge: 1380, gold: 1160 },
      desc: '打造青铜包头冲城锤与云梯盾车，压低围城纳贡所需军力门槛并强化军阵。',
      effectTag: '青铜军团战力 +18% · 围城敌防门槛 -10%',
      goalHint: '研究「攻城器械」攻克周边强邦纳贡',
      ocean: {
        name: '破礁撞角',
        desc: '锻造重型深海青铜破礁撞角与水压投矛架，压低围礁纳贡门槛并强化军阵。',
        effectTag: '礁甲军团战力 +18% · 围礁敌防门槛 -10%',
        goalHint: '研究「破礁撞角」攻克周边强礁纳贡'
      }
    },

    // ----- 第四幕 · 太阳阶梯与铁器前夜（12 项） -----
    {
      id: 'ziggurat_blueprint', tier: 4, name: '太阳阶梯蓝图',
      prereqs: ['solar_priesthood', 'lime_mortar', 'grand_library'],
      cost: { stone: 1080, brick: 82, bronze: 72, knowledge: 1850, gold: 1680 },
      desc: '汇聚全邦建筑师与祭司绘就宏伟蓝图，正式启动四阶奇观「青铜太阳阶梯塔」大工程！',
      effectTag: '开启四阶奇观「青铜太阳阶梯塔」分段施工',
      goalHint: '研究「太阳阶梯蓝图」启动四阶青铜奇观',
      ocean: {
        name: '潮汐神殿蓝图',
        desc: '汇聚全礁邦建筑师与祭司绘就深海巨构蓝图，正式启动四阶奇观「深海青铜潮汐神殿」大工程！',
        effectTag: '开启四阶奇观「深海青铜潮汐神殿」分段施工',
        goalHint: '研究「潮汐神殿蓝图」启动四阶深海青铜奇观'
      }
    },
    {
      id: 'twin_bellows', tier: 4, name: '双风箱鼓风',
      prereqs: ['lost_wax_casting', 'guild_apprentices'],
      cost: { copper: 720, tin: 460, bronze: 88, brick: 82, knowledge: 2020, gold: 1850 },
      fireRelated: true,
      desc: '发明交替送风的双风箱联动高温竖炉，炉温首次逼近熔铁临界线！',
      effectTag: '解锁收官建筑「双风箱高温炉」· 铸铜作业提速 +20%',
      goalHint: '研究「双风箱鼓风」解锁双风箱高温炉',
      ocean: {
        name: '双腔裂隙增压',
        desc: '建造交替加压的双腔热泉超压熔炉，腔内温压首次触及深海炼铁临界线！',
        effectTag: '解锁收官建筑「裂隙超压熔炉」· 压铸作业提速 +20%',
        goalHint: '研究「双腔裂隙增压」解锁裂隙超压熔炉'
      }
    },
    {
      id: 'celestial_navigation', tier: 4, name: '星象航海',
      prereqs: ['sailing_rig', 'grand_library'],
      cost: { lumber: 1050, linen: 72, bronze: 84, knowledge: 2150, gold: 2050 },
      desc: '借星辰方位开辟跨海远洋航线，国库与商路运力全面跃升。',
      effectTag: '额外 +2 被动商路 · 商路运量 +20% · 国库上限 +20%',
      goalHint: '研究「星象航海」大幅扩充商路与金库',
      ocean: {
        name: '洋流声呐导航',
        desc: '借深海声呐回波与主洋流图谱开辟远海干线，珠贝库容与商路运力全面跃升。',
        effectTag: '额外 +2 被动商路 · 商路运量 +20% · 珠贝上限 +20%',
        goalHint: '研究「洋流声呐导航」大幅扩充洋流商路与珠贝库'
      }
    },
    {
      id: 'calendar_astronomy', tier: 4, name: '天文历算',
      prereqs: ['grand_library', 'ziggurat_blueprint'],
      cost: { stone: 1320, bronze: 92, linen: 68, knowledge: 2350, gold: 2200 },
      desc: '依据阶梯塔观测记录精确推算日月食与节气，令大书库知识上限与学者效率跃升！',
      effectTag: '典籍知识上限 +20% · 书吏学者产出 +20%',
      goalHint: '研究「天文历算」为收官科技备足知识上限',
      ocean: {
        name: '潮汐星算',
        desc: '依据神殿观潮仪精确推演月相大潮与洋流周期，令铭典上限与学者效率跃升！',
        effectTag: '潮汐铭典上限 +20% · 铭典学者产出 +20%',
        goalHint: '研究「潮汐星算」为收官科技备足铭典上限'
      }
    },
    {
      id: 'refractory_brick', tier: 4, name: '耐火窑砖',
      prereqs: ['lime_mortar', 'twin_bellows'],
      cost: { stone: 1480, brick: 115, bronze: 98, knowledge: 2550, gold: 2350 },
      fireRelated: true,
      desc: '精选高硅耐火黏土烧结特级炉砖，不仅承受超高温炼铁，也大幅节省奇观造价。',
      effectTag: '奇观各阶造价 -12% · 砖石效率 +14%',
      goalHint: '研究「耐火窑砖」降低奇观造价并提升砖石成品率',
      ocean: {
        name: '深海承压砖',
        desc: '精选富硅玄武岩粉高压凝结特级耐温承压砖，既能衬砌超压熔炉，又大幅节省神殿造价。',
        effectTag: '奇观各阶造价 -12% · 玄武砖效率 +14%',
        goalHint: '研究「深海承压砖」降低神殿造价并提升玄武砖成品率'
      }
    },
    {
      id: 'written_code', tier: 4, name: '成文法典',
      prereqs: ['city_league', 'calendar_astronomy'],
      cost: { stone: 1580, brick: 118, bronze: 108, knowledge: 2800, gold: 2650 },
      desc: '将全邦民商刑税法典刻石颁行天下，高税不满显著缓解，全城邦井然高效。',
      effectTag: '高税士气惩罚 -25% · 全局产出 +5%',
      goalHint: '研究「成文法典」稳定高税治理与全局产能',
      ocean: {
        name: '镌石法典',
        desc: '将全礁邦商贸税律刻石颁行四海，高税不满显著缓解，全礁邦井然高效。',
        effectTag: '高税士气惩罚 -25% · 全局产出 +5%',
        goalHint: '研究「镌石法典」稳定高税治理与全局产能'
      }
    },
    {
      id: 'imperial_tribute', tier: 4, name: '藩邦纳贡体系',
      prereqs: ['bronze_chariots', 'city_league'],
      cost: { bronze: 112, linen: 74, knowledge: 2950, gold: 2850 },
      desc: '规范附庸城邦岁贡与军役体系，贡赋收益大增、全军战力再上层楼！',
      effectTag: '附庸城邦纳贡产出 +35% · 军力 +20% · 税收 +10%',
      goalHint: '研究「藩邦纳贡体系」放大附庸贡赋与国库收益',
      ocean: {
        name: '礁邦贡赋体系',
        desc: '规范附庸礁邦岁贡与防务协约，贡赋收益大增、礁甲军团战力再上层楼！',
        effectTag: '附庸礁邦纳贡产出 +35% · 军力 +20% · 税收 +10%',
        goalHint: '研究「礁邦贡赋体系」放大附庸贡赋与珠贝收益'
      }
    },
    {
      id: 'maritime_charts', tier: 4, name: '青铜海图志',
      prereqs: ['celestial_navigation', 'calendar_astronomy'],
      cost: { linen: 82, bronze: 94, knowledge: 2450, gold: 2280 },
      desc: '将季风航线、浅滩暗礁与城邦港埠系统刻录成册，拓展商路名额与采购议价力。',
      effectTag: '额外 +1 被动商路 · 商路与集市采购 -6% · 典籍知识 +8%',
      goalHint: '研究「青铜海图志」拓宽远洋航线与典籍积累',
      ocean: {
        name: '暗流海图志',
        desc: '将深海暖寒流层、海岭裂口与礁邦商栈详尽铭刻成图，拓展洋流商路与议价力。',
        effectTag: '额外 +1 被动商路 · 商路与广场采购 -6% · 潮汐铭典 +8%',
        goalHint: '研究「暗流海图志」拓宽洋流干线与铭典积累'
      }
    },
    {
      id: 'hematite_study', tier: 4, name: '赤铁矿勘验',
      prereqs: ['twin_bellows', 'calendar_astronomy'],
      cost: { copper: 1080, tin: 680, bronze: 122, knowledge: 3200, gold: 3050 },
      desc: '系统勘探并试验还原高熔点暗红铁矿石，为敲开铁器时代大门奠定关键冶金理论！',
      effectTag: '铜矿/锡矿/石料开采 +25% · 解锁铁器时代收官前置',
      goalHint: '研究「赤铁矿勘验」准备铁器冶炼突破',
      ocean: {
        name: '裂谷铁砂勘验',
        desc: '系统勘测深海裂谷暗红铁砂矿脉并试验高温还原，为敲开铁器时代大门铺平道路！',
        effectTag: '铜矿/锡砂/礁石采掘 +25% · 解锁铁器时代收官前置',
        goalHint: '研究「裂谷铁砂勘验」准备深海铁器突破'
      }
    },
    {
      id: 'proto_bloomery', tier: 4, name: '块炼炉试炼',
      prereqs: ['hematite_study', 'refractory_brick'],
      cost: { copper: 1180, tin: 740, bronze: 132, brick: 122, knowledge: 3320, gold: 3150 },
      fireRelated: true,
      desc: '在耐火高温竖炉中反复试炼铁矿还原，产出首批海绵熟铁坯，距铁器黎明仅一步之遥！',
      effectTag: '双风箱高温炉提速 +15% · 全矿产出 +10% · 铁器收官关键试炼',
      goalHint: '研究「块炼炉试炼」完成铁器冶炼前夜试验',
      ocean: {
        name: '裂隙还原试炼',
        desc: '在超压耐温裂隙熔炉中反复试炼铁砂还原，析出首批深海熟铁坯，距铁器黎明仅一步之遥！',
        effectTag: '超压熔炉提速 +15% · 全矿产出 +10% · 铁器收官关键试炼',
        goalHint: '研究「裂隙还原试炼」完成深海铁器前夜试验'
      }
    },
    {
      id: 'gilded_bronze', tier: 4, name: '鎏金青铜礼器',
      prereqs: ['ziggurat_blueprint', 'refractory_brick', 'guild_apprentices'],
      cost: { bronze: 140, brick: 118, linen: 90, knowledge: 3420, gold: 3300 },
      desc: '将青铜工艺推至登峰造极之境，铸出熠熠生辉的鎏金礼器与顶殿日轮圣徽。',
      effectTag: '青铜 +10%/织物 +12% 效率 · 全局产出 +6% · 士气 +5%',
      goalHint: '研究「鎏金青铜礼器」将青铜文明推至巅峰',
      ocean: {
        name: '辉光青铜礼器',
        desc: '将深海青铜工艺推至巅峰，铸出嵌合发光矿晶的辉光青铜礼器与顶殿潮核。',
        effectTag: '深海青铜 +10%/藻锦 +12% 效率 · 全局产出 +6% · 士气 +5%',
        goalHint: '研究「辉光青铜礼器」将深海青铜文明推至巅峰'
      }
    },
    {
      id: 'dawn_of_iron', tier: 4, name: '块炼熟铁 · 铁器黎明',
      prereqs: ['proto_bloomery', 'gilded_bronze', 'written_code'],
      requiresHighFurnace: true,
      requiresWonderStage: 4,
      cost: { copper: 1350, tin: 880, bronze: 165, brick: 145, knowledge: 3550, gold: 3950 },
      fireRelated: true,
      desc: '在巍然落成的青铜太阳阶梯塔辉映下，双风箱高温炉成功锻出第一批坚硬黑铁——青铜城邦正式跨入铁器时代！',
      effectTag: '完成第 2 时代收官仪式 · 导出铁器时代传承档案',
      goalHint: '建好双风箱高温炉并完工 4/4 青铜奇观后，研究「块炼熟铁 · 铁器黎明」迈向铁器时代！',
      ocean: {
        name: '裂隙熟铁 · 铁器黎明',
        desc: '在璀璨落成的深海青铜潮汐神殿见证下，裂隙超压熔炉成功还原出首批高强熟铁——深海城邦正式跨入铁器时代！',
        effectTag: '完成第 2 时代收官仪式 · 导出铁器时代传承档案',
        goalHint: '建好裂隙超压熔炉并完工 4/4 潮汐神殿后，研究「裂隙熟铁 · 铁器黎明」迈向铁器时代！'
      }
    }
  ];

  // =========================================================================
  // 6. 四阶青铜奇观大工程
  // =========================================================================
  const WONDER_INFO = {
    landName: '青铜太阳阶梯塔',
    landSubtitle: '横跨四阶的城邦宏伟奇观，每完成一阶即获永久国运祝福，4/4 落成是铁器收官前提。',
    oceanName: '深海青铜潮汐神殿',
    oceanSubtitle: '横跨四阶的深海礁邦宏伟奇观，每完成一阶即获永久城邦祝福，4/4 落成是铁器收官前提。'
  };

  const WONDER_STAGES = [
    {
      stage: 1,
      name: '夯石台基',
      oceanName: '玄武潮基',
      desc: '以巨型方石与砖灰夯筑宏阔台基，稳托整座城邦圣塔。',
      oceanDesc: '以互锁玄武巨块与矿质灰浆筑牢深海神殿基盘，稳抗深海暗流。',
      cost: { stone: 1050, lumber: 720, brick: 70, gold: 950 },
      rewardTag: '永久：士气上限 +4% · 砖石效率 +8% · 石料产出 +10%',
      oceanRewardTag: '永久：士气上限 +4% · 玄武砖效率 +8% · 礁石产出 +10%'
    },
    {
      stage: 2,
      name: '三层砖阶',
      oceanName: '三层潮阶',
      desc: '逐层砌起宏伟三层阶梯平台与商贸碑廊，吸引八方商旅云集。',
      oceanDesc: '逐层叠砌三层玄武潮汐圣阶与洋流信标廊，吸引四海商队云集。',
      cost: { stone: 1550, brick: 110, bronze: 80, linen: 56, gold: 1750, knowledge: 2100 },
      rewardTag: '永久：被动商路 +2 条 · 全邦税收 +10%',
      oceanRewardTag: '永久：被动商路 +2 条 · 全邦税收 +10%'
    },
    {
      stage: 3,
      name: '青铜回廊',
      oceanName: '深海青铜廊',
      desc: '以数百尊青铜巨柱环绕顶台并铭刻历法典籍，冶金与学术共振飞跃。',
      oceanDesc: '以数百尊深海青铜巨柱环绕中殿并镌刻潮汐星典，冶金与铭典共振飞跃。',
      cost: { stone: 2250, brick: 150, bronze: 130, linen: 84, gold: 2850, knowledge: 2950 },
      rewardTag: '永久：典籍知识 +12% · 青铜效率 +10% · 知识上限 +200',
      oceanRewardTag: '永久：潮汐铭典 +12% · 深海青铜效率 +10% · 铭典上限 +200'
    },
    {
      stage: 4,
      name: '镀金日轮顶殿 · 奇观落成',
      oceanName: '辉光潮核圣殿 · 神殿落成',
      desc: '将鎏金青铜日轮圣殿安放塔巅，青铜城邦威名远播四海，照亮铁器黎明！',
      oceanDesc: '将辉光青铜潮核圣穹封顶合拢，深海青铜神殿璀璨落成，照亮铁器黎明！',
      cost: { stone: 2950, brick: 205, bronze: 190, linen: 118, gold: 4400, knowledge: 4050 },
      rewardTag: '永久：全局产出 +8% · 解锁铁器时代收官条件',
      oceanRewardTag: '永久：全局产出 +8% · 解锁铁器时代收官条件'
    }
  ];

  // =========================================================================
  // 7. 城邦政体（4 种可选政体 + 初始松散部族共治 anarchy）
  // =========================================================================
  const GOVERNMENTS = [
    {
      id: 'anarchy',
      selectable: false,
      name: '松散部族共治',
      oceanName: '松散礁群共治',
      shortTag: '人口 >12 渐生混乱',
      oceanShortTag: '人口 >12 渐生混乱',
      pros: '无改制负担，适合早期城邦起步。',
      cons: '人口超过 12 后每多 1 人全局产出 -0.5%（最高 -15%），需研究宪章立制。',
      oceanPros: '无改制负担，适合早期礁邦起步。',
      oceanCons: '人口超过 12 后每多 1 人全局产出 -0.5%（最高 -15%），需研究礁邦宪章立制。'
    },
    {
      id: 'autocracy',
      selectable: true,
      name: '王权专制',
      oceanName: '礁王专制',
      shortTag: '军力 +32% · 零厌战 / 士气 -4%',
      oceanShortTag: '军力 +32% · 零厌战 / 士气 -4%',
      pros: '军力 +32%，奇袭与围城征伐零厌战惩罚。',
      cons: '严苛军令令全局士气 -4%。',
      oceanPros: '礁甲军力 +32%，奇袭与围城征伐零厌战惩罚。',
      oceanCons: '严苛军令令全礁邦士气 -4%。'
    },
    {
      id: 'democracy',
      selectable: true,
      name: '公民议事',
      oceanName: '潮汐议事',
      shortTag: '礼乐 +30% · 典籍 +10% / 军力 -10%',
      oceanShortTag: '礼堂 +30% · 铭典 +10% / 军力 -10%',
      pros: '剧场与乐师士气效果 +30%，典籍知识产出 +10%。',
      cons: '议事掣肘导致全军战力 -10%。',
      oceanPros: '声波礼堂与乐师士气效果 +30%，潮汐铭典产出 +10%。',
      oceanCons: '议事掣肘导致礁甲军力 -10%。'
    },
    {
      id: 'oligarchy',
      selectable: true,
      name: '商贾寡头',
      oceanName: '商盟寡头',
      shortTag: '税限 55% · 商贸 -18% / 典籍 -8%',
      oceanShortTag: '税限 55% · 商贸 -18% / 铭典 -8%',
      pros: '高税士气惩罚减半，税率上限提升至 55%，商路与集市采购优惠 +18%。',
      cons: '重利轻学导致典籍知识产出 -8%。',
      oceanPros: '高税士气惩罚减半，税率上限提升至 55%，洋流商路与广场采购优惠 +18%。',
      oceanCons: '重利轻学导致潮汐铭典产出 -8%。'
    },
    {
      id: 'theocracy',
      selectable: true,
      name: '神权祭司',
      oceanName: '潮汐祭司',
      shortTag: '神庙 ×2 · 奇观 -12% / 学者 -15%',
      oceanShortTag: '圣殿 ×2 · 神殿 -12% / 学者 -15%',
      pros: '太阳神庙全局加成翻倍（每座 +4%），青铜奇观各阶造价 -12%。',
      cons: '教义束缚导致书吏学者知识产出 -15%。',
      oceanPros: '潮汐圣殿全局加成翻倍（每座 +4%），深海神殿奇观各阶造价 -12%。',
      oceanCons: '教义束缚导致铭典学者产出 -15%。'
    }
  ];

  // =========================================================================
  // 8. 3 座周边城邦（外交、密探、商盟、奇袭、围城纳贡）
  // =========================================================================
  const NEIGHBORS = [
    {
      id: 'valley_agraria',
      name: '河谷农邦',
      oceanName: '暖流藻邦',
      specialty: '沃野粮仓 · 民风温和',
      oceanSpecialty: '丰沛藻原 · 民风温和',
      mil: 42,
      rel: 58,
      eco: 'food',
      spyCost: 110,
      allyCost: { gold: 420, linen: 16 },
      raidLoot: { gold: 95, food: 140, copper: 38, tin: 18 },
      tribute: { gold: 0.90, food: 2.2, lumber: 1.0 },
      allyProdBonus: 0.03,
      tributeProdBonus: 0.04
    },
    {
      id: 'tin_highlands',
      name: '岭南锡矿邦',
      oceanName: '海岭锡礁邦',
      specialty: '富锡矿脉 · 甲兵强悍',
      oceanSpecialty: '富锡海岭 · 礁甲强悍',
      mil: 72,
      rel: 38,
      eco: 'tin',
      spyCost: 150,
      allyCost: { gold: 640, linen: 26 },
      raidLoot: { gold: 120, copper: 68, tin: 56 },
      tribute: { gold: 1.05, copper: 1.0, tin: 0.85 },
      allyProdBonus: 0.03,
      tributeProdBonus: 0.04
    },
    {
      id: 'bay_emporium',
      name: '海湾商埠',
      oceanName: '洋流商盟',
      specialty: '通商巨港 · 金库丰饶',
      oceanSpecialty: '洋流枢纽 · 珠贝丰饶',
      mil: 56,
      rel: 48,
      eco: 'gold',
      spyCost: 130,
      allyCost: { gold: 540, linen: 22 },
      raidLoot: { gold: 195, copper: 48, tin: 38 },
      tribute: { gold: 1.90, copper: 0.60, tin: 0.45 },
      allyProdBonus: 0.03,
      tributeProdBonus: 0.04
    }
  ];

  // =========================================================================
  // 8B. 2 组互斥城邦理念分岔（DOCTRINES，二选一永久定型，陆/海双文案）
  // =========================================================================
  const DOCTRINES = [
    {
      id: 'fork_expansion',
      act: 2,
      unlockTech: 'city_charter',
      title: '城邦拓业路线',
      oceanTitle: '礁邦拓业路线',
      subtitle: '二选一 · 确立后永久生效',
      choices: [
        {
          id: 'maritime_commerce',
          name: '海商重贸派',
          oceanName: '洋流重贸派',
          shortStat: '商路 +2 · 采购 -10% · 税收 +8%',
          oceanShortStat: '商路 +2 · 采购 -10% · 税收 +8%',
          flawShort: '军力 -8%',
          oceanFlawShort: '礁甲军力 -8%',
          desc: '倾全邦之力开辟河海商网，以黄金与商队称雄列邦，但常备军备略显单薄。',
          oceanDesc: '倾全礁邦之力打通深海洋流干线，以珠贝与商舟纵横四海，但防务略显薄弱。',
          mods: { routeCapBonus: 2, tradeDiscountMult: 0.90, taxBonus: 0.08, armyMult: 0.92 }
        },
        {
          id: 'frontier_hegemony',
          name: '陆疆拓土派',
          oceanName: '海岭拓疆派',
          shortStat: '军力 +22% · 采矿 +14% · 建造 -6%',
          oceanShortStat: '礁甲军力 +22% · 采矿 +14% · 建造 -6%',
          flawShort: '商路采购 +8%',
          oceanFlawShort: '商路采购 +8%',
          desc: '深耕边塞铜锡矿脉与常备青铜军阵，以坚实城防与铁血拓土立威，对外商贸稍逊。',
          oceanDesc: '深耕海岭裂谷矿带与重甲礁卫，以铜戟礁壁威慑四海，对外洋流商贸稍逊。',
          mods: { armyMult: 1.22, oreMult: 1.14, buildCostMult: 0.94, tradeDiscountMult: 1.08 }
        }
      ]
    },
    {
      id: 'fork_order',
      act: 3,
      unlockTech: 'civic_theatre',
      title: '城邦治世理念',
      oceanTitle: '礁邦治世理念',
      subtitle: '二选一 · 确立后永久生效',
      choices: [
        {
          id: 'codified_law',
          name: '成文法典派',
          oceanName: '铭石法典派',
          shortStat: '重税罚 -20% · 典籍 +12% · 成品 +6%',
          oceanShortStat: '重税罚 -20% · 铭典 +12% · 成品 +6%',
          flawShort: '士气 -2%',
          oceanFlawShort: '士气 -2%',
          desc: '以严明成文法度与统一度量治邦，书吏与工坊井然有序，唯条规繁严略损松弛。',
          oceanDesc: '以严明玄武铭法统筹税账与工室，铭典与压铸并进，唯法度森严略损闲适。',
          mods: { highTaxPenMult: 0.80, knowledgeMult: 1.12, craftYieldBonus: 0.06, moraleDelta: -2 }
        },
        {
          id: 'civic_rites',
          name: '礼乐教化派',
          oceanName: '声波礼乐派',
          shortStat: '士气 +5% · 上限 +4% · 奇观省 8%',
          oceanShortStat: '士气 +5% · 上限 +4% · 神殿省 8%',
          flawShort: '税率上限 -5%',
          oceanFlawShort: '税率上限 -5%',
          desc: '以剧场礼乐、太阳祭礼与公民德化凝聚人心，齐心共筑青铜奇观，但不宜横征暴敛。',
          oceanDesc: '以深海和鸣礼堂与潮汐大典凝聚族群共鸣，齐心筑造潮汐神殿，但不宜重税压榨。',
          mods: { moraleDelta: 5, maxMoraleBonus: 4, wonderCostMult: 0.92, maxTaxDelta: -5 }
        }
      ]
    }
  ];

  // =========================================================================
  // 8C. 14 项青铜城邦抉择事件（DILEMMA_EVENTS，陆/海双文案，2–3 个有意义抉择）
  // =========================================================================
  const DILEMMA_EVENTS = [
    {
      id: 'tin_caravan',
      minTech: null,
      title: '远方锡商商队',
      oceanTitle: '远海锡砂商舟',
      tag: '商贸奇遇',
      oceanTag: '洋流商遇',
      desc: '一支风尘仆仆的远方商队载着珍贵锡矿与异域矿图途经城邦，愿与城邦交易或借宿休整。',
      oceanDesc: '一支横渡深海海沟的远航商舟载着珍稀海岭锡砂与矿带图谱途经礁邦，愿与礁邦互市。',
      choices: [
        {
          id: 'buy_ore',
          label: '出资收购铜锡矿料',
          oceanLabel: '出资收购热泉铜锡',
          hint: '消耗少量粮/币，立获铜矿与锡矿补给',
          oceanHint: '消耗少量藻贝/珠贝，立获热泉铜矿与海岭锡砂',
          cost: { food: 45 },
          reward: { copper: 38, tin: 26 },
          log: '商队留下满满一车铜锡矿料，铸坊备料顿时宽裕！',
          oceanLog: '远海商舟卸下满舱热泉铜矿与海岭锡砂，铸室备料顿时宽裕！'
        },
        {
          id: 'feast_map',
          label: '设宴款待换取探矿图',
          oceanLabel: '礼遇商队换取矿脉图',
          hint: '耗 35 口粮 · 60秒采矿 +18% 并得典籍',
          oceanHint: '耗 35 藻贝 · 60秒采矿 +18% 并得铭典',
          cost: { food: 35 },
          reward: { knowledge: 28 },
          buff: { id: 'evt_mine_map', label: '探矿秘图', duration: 60, mods: { oreMult: 1.18, stoneMult: 1.12 } },
          log: '商队首领欣然赠出沿途矿脉图，矿工效率大幅提升！',
          oceanLog: '商舟领航员欣然献出深海裂谷矿图，采矿员效率大幅提升！'
        },
        {
          id: 'collect_toll',
          label: '按例征收过境泊税',
          oceanLabel: '按例征收航道过境税',
          hint: '零花费 · 立获国库货币或石料',
          oceanHint: '零花费 · 立获珠贝或玄武礁石',
          reward: { gold: 65, stone: 35 },
          log: '税关按章征收过境泊税，国库平添一笔进账。',
          oceanLog: '礁邦按章征收洋流航道税，国库平添一笔进账。'
        }
      ]
    },
    {
      id: 'alloy_debate',
      minTech: 'bronze_smelting',
      title: '铸坊配比之争',
      oceanTitle: '裂隙合金配比之议',
      tag: '冶金抉择',
      oceanTag: '铸室抉择',
      desc: '城邦铸铜大匠就铜锡配比争执不下：一方主张加锡精铸硬铜兵甲，一方主张量产农具器皿。',
      oceanDesc: '深海合金铸师就铜锡配比争执不下：一方主张高锡锻造重型铜戟，一方主张量产采掘用具。',
      choices: [
        {
          id: 'high_tin',
          label: '精铸高锡军备青铜',
          oceanLabel: '压铸高锡重甲合金',
          hint: '耗 24 锡矿 · 获青铜锭 +5 · 60秒军力 +14%',
          oceanHint: '耗 24 锡砂 · 获深海青铜锭 +5 · 60秒军力 +14%',
          cost: { tin: 24 },
          reward: { bronze: 5 },
          buff: { id: 'evt_hard_alloy', label: '精铸硬铜', duration: 60, mods: { armyMult: 1.14 } },
          log: '新一批高锡青铜刃甲寒光凛冽，全军士气与战力倍增！',
          oceanLog: '新一批高锡耐蚀合金长戟出室，礁甲卫士战力倍增！'
        },
        {
          id: 'mass_tools',
          label: '量产农工日用青铜器',
          oceanLabel: '量产藻庄采掘合金器',
          hint: '零花费 · 60秒铸铜提速 +22% 且粮产 +10%',
          oceanHint: '零花费 · 60秒压铸提速 +22% 且藻产 +10%',
          buff: { id: 'evt_civil_bronze', label: '民用铜器', duration: 60, mods: { craftSpeedMult: 1.22, foodMult: 1.10 } },
          log: '新铸青铜工具迅速分发田野工坊，全邦生产提速！',
          oceanLog: '新铸耐蚀合金耙具分发各处藻庄与工室，全礁邦生产提速！'
        }
      ]
    },
    {
      id: 'harvest_tithe',
      minTech: null,
      title: '丰年余粮处置',
      oceanTitle: '暖汛藻贝盈余',
      tag: '民生内政',
      oceanTag: '礁邦民生',
      desc: '本季风调雨顺，庄园余粮颇丰。长老们请示如何处置这批盈余粮食。',
      oceanDesc: '本季暖流充沛，潮汐藻庄藻贝大丰。议事官请示如何处置这批盈余藻贝。',
      choices: [
        {
          id: 'distribute',
          label: '分粮惠民、休养生息',
          oceanLabel: '均分藻贝、休养生息',
          hint: '零花费 · 60秒士气 +6% 且人口增长加快',
          oceanHint: '零花费 · 60秒士气 +6% 且人口增长加快',
          buff: { id: 'evt_feast_pop', label: '惠民分粮', duration: 60, mods: { moraleDelta: 6, popGrowthMult: 1.30 } },
          log: '城邦开仓惠民，街巷欢声一片，新迁人口络绎不绝！',
          oceanLog: '礁邦均分丰收藻贝，各处礁宅欢欣鼓舞，人口增速加快！'
        },
        {
          id: 'store_silo',
          label: '悉数收归官仓备荒',
          oceanLabel: '悉数入库承压保鲜仓',
          hint: '立获 +110 粮食 · 45秒士气 -2%',
          oceanHint: '立获 +110 藻贝粮产 · 45秒士气 -2%',
          reward: { food: 110 },
          buff: { id: 'evt_strict_store', label: '官仓统收', duration: 45, mods: { moraleDelta: -2 } },
          log: '官仓颗粒归仓，虽略有怨言，却为寒季备足底气。',
          oceanLog: '承压保鲜仓悉数满储，虽略有微词，却为寒流期备足余粮。'
        },
        {
          id: 'barter_stone',
          label: '以余粮换取建材石料',
          oceanLabel: '以盈余换取玄武礁石',
          hint: '零花费 · 立获石料 +55 与木材 +45',
          oceanHint: '零花费 · 立获玄武礁石 +55 与巨藻韧木 +45',
          reward: { stone: 55, lumber: 45 },
          log: '周边采石队以优质建材换走余粮，城建进度大进！',
          oceanLog: '周边采礁队以厚重玄武礁石换走盈余藻贝，营建进度大进！'
        }
      ]
    },
    {
      id: 'wandering_scholars',
      minTech: 'clay_tablets',
      title: '游方书吏求栖',
      oceanTitle: '远游铭典师来访',
      tag: '学术典籍',
      oceanTag: '深海铭典',
      desc: '几位携带古历算卷轴的游方书吏慕名来到城邦，愿在书库讲学并校勘冶金与星算泥板。',
      oceanDesc: '几位携带古老潮汐刻板的深海铭典师顺流而至，愿在铭典馆校勘冶金与星算刻石。',
      choices: [
        {
          id: 'sponsor',
          label: '重礼延揽入书库',
          oceanLabel: '重礼延揽入铭典馆',
          hint: '耗 50 口粮 · 获大量典籍知识 · 60秒学者 +22%',
          oceanHint: '耗 50 藻贝 · 获大量潮汐铭典 · 60秒学者 +22%',
          cost: { food: 50 },
          reward: { knowledge: 95 },
          buff: { id: 'evt_scholar_boom', label: '群贤讲学', duration: 60, mods: { knowledgeMult: 1.22 } },
          log: '游方学者在书库开坛讲学，典籍积累突飞猛进！',
          oceanLog: '远游铭师在铭典馆讲授潮汐星算，铭典积累突飞猛进！'
        },
        {
          id: 'copy_scrolls',
          label: '仅抄录实用工坊图谱',
          oceanLabel: '仅拓印实用工室刻板',
          hint: '零花费 · 获小额知识 · 45秒工坊提速 +14%',
          oceanHint: '零花费 · 获小额铭典 · 45秒工室提速 +14%',
          reward: { knowledge: 35 },
          buff: { id: 'evt_craft_notes', label: '工艺图谱', duration: 45, mods: { craftSpeedMult: 1.14 } },
          log: '工匠们抄得几页精妙工艺图谱，打造速度悄然加快。',
          oceanLog: '工匠们拓下数块精妙刻板，铸压与织锦速度悄然加快。'
        }
      ]
    },
    {
      id: 'border_skirmish',
      minTech: 'bronze_levy',
      title: '边塞商道摩擦',
      oceanTitle: '海岭航道摩擦',
      tag: '边防外交',
      oceanTag: '海防外交',
      desc: '城邦巡逻甲兵在边境矿道与邻邦押运队发生争执，对方指责我方越界采矿。',
      oceanDesc: '礁甲巡逻卫士在海岭裂谷与邻礁护航队发生对峙，对方指责我方越界采掘锡砂。',
      choices: [
        {
          id: 'show_force',
          label: '陈兵施压、索取赔付',
          oceanLabel: '列阵施压、索取矿赔',
          hint: '立获铜/锡/币 · 全邻邦关系 -8',
          oceanHint: '立获热泉铜/锡砂/珠贝 · 全邻礁关系 -8',
          reward: { copper: 48, tin: 30, gold: 80 },
          relDelta: -8,
          log: '我方青铜矛阵逼退对方，收缴一批矿料赔付，但邻邦戒心加重。',
          oceanLog: '我方礁甲阵列逼退对方，收缴一批矿砂赔付，但邻礁戒心加重。'
        },
        {
          id: 'diplomacy',
          label: '遣使赠礼、共护商道',
          oceanLabel: '遣使和解、共护航道',
          hint: '耗 55 国库货币 · 全邻邦关系 +10 · 60秒商路运量 +18%',
          oceanHint: '耗 55 珠贝 · 全邻礁关系 +10 · 60秒商路运量 +18%',
          cost: { gold: 55 },
          relDelta: 10,
          buff: { id: 'evt_trade_peace', label: '商道和睦', duration: 60, mods: { tradeVolMult: 1.18 } },
          log: '双方化干戈为玉帛，往来商船络绎不绝！',
          oceanLog: '双方重修旧好，洋流商舟往来更加顺畅！'
        },
        {
          id: 'fortify_border',
          label: '就地加固边防哨所',
          oceanLabel: '就地加固海岭警戒哨',
          hint: '耗 45 石料 · 75秒全军战力 +18%',
          oceanHint: '耗 45 玄武礁石 · 75秒礁甲军力 +18%',
          cost: { stone: 45 },
          buff: { id: 'evt_border_fort', label: '边防戒备', duration: 75, mods: { armyMult: 1.18 } },
          log: '边塞哨台加固完毕，驻军士气高昂。',
          oceanLog: '海岭警戒哨加固完毕，礁甲卫队严阵以待。'
        }
      ]
    },
    {
      id: 'merchant_guild_charter',
      minTech: 'agora_market',
      title: '商行请立特许',
      oceanTitle: '商盟请颁特许',
      tag: '集市商贸',
      oceanTag: '广场商贸',
      desc: '几家大商行愿一次性献纳丰厚特许金，换取集市摊位的优先分配权。',
      oceanDesc: '几支大型洋流货队愿献纳丰厚珠贝特许金，换取暖流易货广场核心泊位权。',
      choices: [
        {
          id: 'grant_charter',
          label: '准许特许、充实国库',
          oceanLabel: '准许特许、充实珠贝库',
          hint: '立获 +180 金币 · 45秒士气 -3%',
          oceanHint: '立获 +180 珠贝 · 45秒士气 -3%',
          reward: { gold: 180 },
          buff: { id: 'evt_guild_monopoly', label: '商行特许', duration: 45, mods: { moraleDelta: -3 } },
          log: '国库骤添巨额特许金，小商贩虽有微词但市场照常运转。',
          oceanLog: '珠贝国库骤添巨额特许金，散户虽有微词但广场运转如常。'
        },
        {
          id: 'free_agora',
          label: '维持自由平价集市',
          oceanLabel: '维持自由平价易货场',
          hint: '零花费 · 60秒士气 +4% · 采购优惠额外 -8%',
          oceanHint: '零花费 · 60秒士气 +4% · 采购优惠额外 -8%',
          buff: { id: 'evt_free_market', label: '平价盛市', duration: 60, mods: { moraleDelta: 4, buyDiscMult: 0.92 } },
          log: '公平开放的集市引来八方客商，百货价格更趋实惠！',
          oceanLog: '公平开放的暖流广场引来八方货舟，采购价格更趋实惠！'
        }
      ]
    },
    {
      id: 'silt_flood',
      minTech: 'bronze_plough',
      title: '灌渠泥沙淤积',
      oceanTitle: '暖流导渠礁砂淤塞',
      tag: '水利农事',
      oceanTag: '藻庄导流',
      desc: '连日水势暴涨带来大量泥沙，灌溉主渠出现淤塞，若不疏浚恐影响庄园收成。',
      oceanDesc: '深海强涌携来大量玄武碎砂，堵塞潮汐藻庄导流槽，若不清理恐影响藻贝生长。',
      choices: [
        {
          id: 'dredge_canal',
          label: '调拨石料彻底清淤',
          oceanLabel: '调拨礁石彻底清障',
          hint: '耗 55 石料 · 获 75 粮食 · 75秒粮产 +20%',
          oceanHint: '耗 55 玄武礁石 · 获 75 藻贝 · 75秒藻产 +20%',
          cost: { stone: 55 },
          reward: { food: 75 },
          buff: { id: 'evt_fresh_canal', label: '新渠畅流', duration: 75, mods: { foodMult: 1.20 } },
          log: '肥沃淤泥铺上田垄、石渠焕然一新，农产大幅提升！',
          oceanLog: '富矿沉积润泽礁坪、导流槽畅通无阻，藻贝大丰收！'
        },
        {
          id: 'minimal_fix',
          label: '仅做临时清障节省建材',
          oceanLabel: '仅做临时疏通节省礁石',
          hint: '零花费 · 35秒粮产 -8%',
          oceanHint: '零花费 · 35秒藻产 -8%',
          buff: { id: 'evt_silt_slow', label: '渠流稍缓', duration: 35, mods: { foodMult: 0.92 } },
          log: '省下了一批石料，但近几日灌溉水势略缓。',
          oceanLog: '省下了一批玄武礁石，但近几日暖流循环略缓。'
        }
      ]
    },
    {
      id: 'oracle_omen',
      minTech: 'city_charter',
      title: '日食天象异兆',
      oceanTitle: '大潮引力异象',
      tag: '城邦风潮',
      oceanTag: '潮汐异象',
      desc: '白昼天色微暗、星象奇异，城邦市井议论纷纷，祭司、学者与工匠各有主张。',
      oceanDesc: '海流罕见逆旋、深海生物荧光骤亮，礁邦各部议论纷纷，祭司、学者与铸师各有主张。',
      choices: [
        {
          id: 'hold_rite',
          label: '举行盛大礼祭安抚城民',
          oceanLabel: '举行潮汐和鸣安抚族群',
          hint: '耗 65 口粮 · 75秒士气 +7% 且全局产出 +5%',
          oceanHint: '耗 65 藻贝 · 75秒士气 +7% 且全局产出 +5%',
          cost: { food: 65 },
          buff: { id: 'evt_rite_bless', label: '礼祭同心', duration: 75, mods: { moraleDelta: 7, globalBonus: 0.05 } },
          log: '庄严盛大的礼祭化解了不安，全城邦空前团结！',
          oceanLog: '庄严共振的潮汐和鸣化解了不安，全礁邦空前团结！'
        },
        {
          id: 'record_omen',
          label: '令书吏全程观测记入历法',
          oceanLabel: '令铭师全程测算记入潮典',
          hint: '零花费 · 获 +120 知识 · 60秒学者产出 +18%',
          oceanHint: '零花费 · 获 +120 铭典 · 60秒学者产出 +18%',
          reward: { knowledge: 120 },
          buff: { id: 'evt_omen_study', label: '历算突破', duration: 60, mods: { knowledgeMult: 1.18 } },
          log: '学者详尽记录异象周期，城邦历算水平再上一层楼！',
          oceanLog: '铭典学者详尽记录逆潮周期，潮汐星算水准大幅跃升！'
        },
        {
          id: 'push_forge',
          label: '趁众心专注加紧工坊赶工',
          oceanLabel: '趁热泉涌动加紧工室压铸',
          hint: '零花费 · 60秒全工坊提速 +25% · 40秒士气 -2%',
          oceanHint: '零花费 · 60秒全工室提速 +25% · 40秒士气 -2%',
          buff: { id: 'evt_forge_rush', label: '加急赶铸', duration: 60, mods: { craftSpeedMult: 1.25, moraleDelta: -2 } },
          log: '工坊炉火不歇、叮当成片，成品产出显著提速！',
          oceanLog: '深海铸室借热泉强压连轴赶工，成品产出显著提速！'
        }
      ]
    },
    {
      id: 'master_artisan_visit',
      minTech: 'brick_firing',
      title: '异邦大匠来投',
      oceanTitle: '远海巨匠来访',
      tag: '匠艺传习',
      oceanTag: '深海匠艺',
      desc: '一位精通砖石拱券与织机工艺的流浪大匠途径城邦，愿留下来指导本地工匠。',
      oceanDesc: '一位精通玄武压砖与藻锦织艺的深海巨匠游历至此，愿驻留指导礁邦工室。',
      choices: [
        {
          id: 'hire_master',
          label: '高薪礼聘为工坊总师',
          oceanLabel: '高薪礼聘为工室总师',
          hint: '耗 90 货币 · 立获砖石 +12 · 75秒工坊提速 +24%',
          oceanHint: '耗 90 珠贝 · 立获玄武砖 +12 · 75秒工室提速 +24%',
          cost: { gold: 90 },
          reward: { brick: 12 },
          buff: { id: 'evt_master_craft', label: '大匠督造', duration: 75, mods: { craftSpeedMult: 1.24 } },
          log: '大匠改良窑模与织梭，工坊产能与成色双双跃升！',
          oceanLog: '巨匠改良压砖石模与骨梭，工室产能与成色双双跃升！'
        },
        {
          id: 'repair_homes',
          label: '请其义务修缮民居街巷',
          oceanLabel: '请其协助修缮礁宅廊道',
          hint: '零花费 · 立获石料 +70 · 60秒士气 +5%',
          oceanHint: '零花费 · 立获玄武礁石 +70 · 60秒士气 +5%',
          reward: { stone: 70 },
          buff: { id: 'evt_civic_repair', label: '街巷焕新', duration: 60, mods: { moraleDelta: 5 } },
          log: '街坊民居焕然一新，城民交口称赞！',
          oceanLog: '礁宅拱廊整修一新，礁邦族人交口称赞！'
        }
      ]
    },
    {
      id: 'smuggler_ring',
      minTech: 'river_wharf',
      title: '港埠走私暗网',
      oceanTitle: '暗流走私团伙',
      tag: '港务治理',
      oceanTag: '商栈治理',
      desc: '税官在河港货栈查获一批避税私货，背后牵连往来各邦的隐秘商道。',
      oceanDesc: '账官在洋流商栈查获一批避税私运矿砂，背后牵连深海各礁的隐秘航线。',
      choices: [
        {
          id: 'seize_goods',
          label: '铁腕查抄、悉数充公',
          oceanLabel: '铁腕查抄、悉数充公',
          hint: '立获货币 +140、铜 +45、锡 +30 · 30秒商路运量 -12%',
          oceanHint: '立获珠贝 +140、铜 +45、锡砂 +30 · 30秒商路运量 -12%',
          reward: { gold: 140, copper: 45, tin: 30 },
          buff: { id: 'evt_port_crackdown', label: '严查港务', duration: 30, mods: { tradeVolMult: 0.88 } },
          log: '大宗走私矿货充入官库，港埠盘查令近期航运略缓。',
          oceanLog: '大宗走私矿砂充入礁库，商栈盘查令近期航运略缓。'
        },
        {
          id: 'recruit_network',
          label: '招安纳入情报暗网',
          oceanLabel: '招安纳入暗流情报网',
          hint: '耗 60 货币 · 获 +90 知识 · 全邻邦情报 +1',
          oceanHint: '耗 60 珠贝 · 获 +90 铭典 · 全邻礁情报 +1',
          cost: { gold: 60 },
          reward: { knowledge: 90 },
          intelAll: 1,
          log: '走私头目归顺密探行会，周边城邦虚实尽入掌中！',
          oceanLog: '暗流头目归顺情报坊，周边礁邦虚实尽入掌中！'
        },
        {
          id: 'tax_amnesty',
          label: '补缴重税准其合法通商',
          oceanLabel: '补缴重税准其合法通航',
          hint: '零花费 · 60秒全邦税收 +20% · 45秒士气 -2%',
          oceanHint: '零花费 · 60秒全礁税收 +20% · 45秒士气 -2%',
          buff: { id: 'evt_customs_boom', label: '商税补征', duration: 60, mods: { taxBonus: 0.20, moraleDelta: -2 } },
          log: '私商补缴高额关税转为正商，国库税收显著攀升！',
          oceanLog: '私航队补缴高额税款转为正商，珠贝税收显著攀升！'
        }
      ]
    },
    {
      id: 'epic_poet',
      minTech: 'civic_theatre',
      title: '史诗吟游乐师',
      oceanTitle: '深海长歌乐师',
      tag: '礼乐文化',
      oceanTag: '声波礼乐',
      desc: '一位享誉列邦的史诗乐师登临露天剧场，愿为本邦谱写青铜创邦史诗。',
      oceanDesc: '一位声名远播的深海长歌乐师来到声波礼堂，愿为本礁邦谱写远古创邦和鸣诗篇。',
      choices: [
        {
          id: 'patron_epic',
          label: '资助编纂城邦史诗',
          oceanLabel: '资助谱写礁邦长歌',
          hint: '耗 100 货币 · 获 +135 知识 · 75秒士气 +8%',
          oceanHint: '耗 100 珠贝 · 获 +135 铭典 · 75秒士气 +8%',
          cost: { gold: 100 },
          reward: { knowledge: 135 },
          buff: { id: 'evt_epic_song', label: '创邦史诗', duration: 75, mods: { moraleDelta: 8 } },
          log: '恢弘史诗在剧场连演数日，城邦士气与典籍齐飞！',
          oceanLog: '恢弘长歌在声波礼堂回荡不绝，礁邦士气与铭典齐飞！'
        },
        {
          id: 'tour_neighbors',
          label: '遣其巡演周边三城邦',
          oceanLabel: '遣其巡演周边三礁邦',
          hint: '零花费 · 全邻邦关系 +12 · 60秒全局产出 +5%',
          oceanHint: '零花费 · 全邻礁关系 +12 · 60秒全局产出 +5%',
          relDelta: 12,
          buff: { id: 'evt_soft_power', label: '礼乐远播', duration: 60, mods: { globalBonus: 0.05 } },
          log: '乐师巡演四方，周边城邦对我邦赞誉有加，商旅云集！',
          oceanLog: '长歌巡演四海，周边礁邦对我礁邦赞誉有加，商旅云集！'
        }
      ]
    },
    {
      id: 'tax_revolt_rumor',
      minTech: 'tax_law',
      title: '税率风波流言',
      oceanTitle: '潮税怨言风波',
      tag: '国库治理',
      oceanTag: '礁邦税政',
      desc: '坊间流传国库即将加征苛捐的谣言，几处工坊与商铺出现观望情绪。',
      oceanDesc: '各处礁区流传珠贝司库即将加征重税的传闻，几处工室与货栈出现观望情绪。',
      choices: [
        {
          id: 'tax_rebate',
          label: '颁布恩诏退还部分商税',
          oceanLabel: '颁布恩诏退还部分潮税',
          hint: '耗 85 货币 · 60秒士气 +8%',
          oceanHint: '耗 85 珠贝 · 60秒士气 +8%',
          cost: { gold: 85 },
          buff: { id: 'evt_tax_grace', label: '轻徭安民', duration: 60, mods: { moraleDelta: 8 } },
          log: '退税恩诏立竿见影，流言消散、全邦士气大振！',
          oceanLog: '退税通告立竿见影，传闻消散、全礁邦士气大振！'
        },
        {
          id: 'publish_ledger',
          label: '张榜公开司库税账',
          oceanLabel: '刻石公开珠贝账目',
          hint: '耗 60 知识 · 75秒全邦税收 +15% 且士气 +3%',
          oceanHint: '耗 60 铭典 · 75秒全礁税收 +15% 且士气 +3%',
          cost: { knowledge: 60 },
          buff: { id: 'evt_open_ledger', label: '明账公信', duration: 75, mods: { taxBonus: 0.15, moraleDelta: 3 } },
          log: '清晰透明的泥板账目赢得公信，纳税愈发踊跃！',
          oceanLog: '清晰透明的玄武铭账赢得公信，交纳潮税愈发踊跃！'
        },
        {
          id: 'enforce_tax',
          label: '强令按章足额完税',
          oceanLabel: '强令按章足额交纳',
          hint: '立获 +160 货币 · 45秒士气 -4%',
          oceanHint: '立获 +160 珠贝 · 45秒士气 -4%',
          reward: { gold: 160 },
          buff: { id: 'evt_iron_tax', label: '严征商税', duration: 45, mods: { moraleDelta: -4 } },
          log: '税官强力催征充盈国库，但街巷士气一时低迷。',
          oceanLog: '账官强力催征充盈珠贝库，但各区士气一时低迷。'
        }
      ]
    },
    {
      id: 'wonder_quarry_vein',
      minTech: 'ziggurat_blueprint',
      title: '奇观石场奇脉',
      oceanTitle: '圣殿玄武晶脉',
      tag: '奇观工程',
      oceanTag: '神殿工程',
      desc: '为青铜奇观采石的工队劈开岩壁，竟发现一条罕见的洁白整石与伴生矿脉！',
      oceanDesc: '为深海潮汐神殿开采基石的工队凿开裂壁，竟发现一条罕见的致密玄武晶岩脉！',
      choices: [
        {
          id: 'quarry_wonder',
          label: '全力开采供给奇观施工',
          oceanLabel: '全力采掘供给神殿施工',
          hint: '立获石料 +260 与烧制砖石 +22',
          oceanHint: '立获玄武礁石 +260 与凝结玄武砖 +22',
          reward: { stone: 260, brick: 22 },
          log: '整批优质巨石与硬砖直运王庭高台，奇观工程提速！',
          oceanLog: '整批致密玄武岩块与厚砖直运神殿基座，工程大幅提速！'
        },
        {
          id: 'carve_relics',
          label: '精雕青铜礼器献祭神殿',
          oceanLabel: '精雕辉光礼器献祭圣殿',
          hint: '立获青铜锭 +16、知识 +150 · 60秒士气 +6%',
          oceanHint: '立获深海青铜锭 +16、铭典 +150 · 60秒士气 +6%',
          reward: { bronze: 16, knowledge: 150 },
          buff: { id: 'evt_relic_glory', label: '礼器辉光', duration: 60, mods: { moraleDelta: 6 } },
          log: '瑰丽礼器陈列神殿，观者叹为观止，城邦威望远播！',
          oceanLog: '瑰丽辉光礼器陈列圣殿，全礁邦士气高昂！'
        }
      ]
    },
    {
      id: 'iron_meteor_find',
      minTech: 'twin_bellows',
      title: '天外陨铁坠落',
      oceanTitle: '深海陨铁矿核',
      tag: '铁器前兆',
      oceanTag: '深海异矿',
      desc: '一块漆黑沉重的天外陨铁坠落城郊，其硬度远超寻常青铜，引得全邦冶匠与学者争相围观！',
      oceanDesc: '一块漆黑致密的深海陨铁矿核沉落海岭，其强度远超深海青铜，引得铸师与铭师争相探勘！',
      choices: [
        {
          id: 'study_meteor',
          label: '送入大书库拆解研析',
          oceanLabel: '送入大铭殿拆解研析',
          hint: '立获 +260 典籍知识 · 75秒学者产出 +25%',
          oceanHint: '立获 +260 潮汐铭典 · 75秒学者产出 +25%',
          reward: { knowledge: 260 },
          buff: { id: 'evt_iron_study', label: '陨铁研析', duration: 75, mods: { knowledgeMult: 1.25 } },
          log: '学者从陨铁晶纹中悟出高温炼铁奥秘，距铁器黎明更近一步！',
          oceanLog: '铭典学者从陨铁矿核中悟出超压还原奥秘，距铁器黎明更近一步！'
        },
        {
          id: 'forge_weapon',
          label: '试锻锋锐仪仗兵刃',
          oceanLabel: '试锻高强合金长戟',
          hint: '立获青铜锭 +18 · 90秒全军战力 +22%',
          oceanHint: '立获深海青铜锭 +18 · 90秒礁甲军力 +22%',
          reward: { bronze: 18 },
          buff: { id: 'evt_meteor_blade', label: '陨铁神兵', duration: 90, mods: { armyMult: 1.22 } },
          log: '陨铁包刃的仪仗长矛寒芒夺目，周边强邦闻风敬畏！',
          oceanLog: '陨铁嵌刃的深海长戟锐不可当，周边强礁闻风敬畏！'
        },
        {
          id: 'enshrine_meteor',
          label: '供奉神殿鼓舞国运',
          oceanLabel: '供奉圣殿振奋礁运',
          hint: '75秒全局产出 +8% 且士气 +6%',
          oceanHint: '75秒全局产出 +8% 且士气 +6%',
          buff: { id: 'evt_sky_gift', label: '天赐祥瑞', duration: 75, mods: { globalBonus: 0.08, moraleDelta: 6 } },
          log: '城民视陨铁为时代更迭之瑞兆，百业干劲倍增！',
          oceanLog: '族人视深海陨铁为纪元跃升之瑞兆，百业干劲倍增！'
        }
      ]
    }
  ];

  // =========================================================================
  // 9. 连续四季循环（90 秒/季，取代生硬昼夜切换）、天气与袭扰模板
  // =========================================================================
  const DAYS_PER_SEASON = 30;
  const SECONDS_PER_DAY = 3.0;
  const SECONDS_PER_SEASON = 90.0;

  const SEASONS = [
    {
      id: 'spring', name: '春季', icon: '🌸', oceanIcon: '🌊',
      landBadge: '🌸 春季 · 暖风开航',
      oceanBadge: '🌊 春季 · 暖潮初涌',
      foodMult: 1.12, winterCold: false, summerHeat: false,
      desc: '暖风开航、春耕勃发，粮食产出 +12%',
      oceanDesc: '暖潮初涌、浮游丰沛，藻贝粮产 +12%'
    },
    {
      id: 'summer', name: '夏季', icon: '☀', oceanIcon: '☀',
      landBadge: '☀ 夏季 · 烈日丰收',
      oceanBadge: '☀ 夏季 · 透亮碧流',
      foodMult: 1.08, winterCold: false, summerHeat: true,
      desc: '烈日充沛、商贸兴旺，粮产 +8%，偶发旱情',
      oceanDesc: '透亮碧流、洋流畅达，藻产 +8%，偶发贫营养期'
    },
    {
      id: 'autumn', name: '秋季', icon: '🍁', oceanIcon: '🪸',
      landBadge: '🍁 秋季 · 金秋商汛',
      oceanBadge: '🪸 秋季 · 琥珀丰汛',
      foodMult: 1.18, winterCold: false, summerHeat: false,
      desc: '金秋商汛、丰收收税，粮食产出 +18%',
      oceanDesc: '琥珀丰汛、暖流厚积，藻贝收成 +18%'
    },
    {
      id: 'winter', name: '冬季', icon: '❄', oceanIcon: '❄',
      landBadge: '❄ 冬季 · 霜雪围炉',
      oceanBadge: '❄ 冬季 · 寒流清澈',
      foodMult: 0.76, winterCold: true, summerHeat: false,
      desc: '霜雪清朗、围炉铸铜，农产 -24%，怕冷物种更受影响',
      oceanDesc: '寒流清澈、热泉映辉，藻贝 -24%，怕冷物种更受影响'
    }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   landName: '晴朗', oceanName: '透亮暖流', icon: '☀',  prodMult: 1.03, moraleMod: 3,  isSunny: true,  isWet: false, isDrought: false, isCold: false },
    cloudy:  { id: 'cloudy',  landName: '多云', oceanName: '平稳暗流', icon: '☁',  prodMult: 1.00, moraleMod: 0,  isSunny: false, isWet: false, isDrought: false, isCold: false },
    rain:    { id: 'rain',    landName: '细雨', oceanName: '丰沛洋流', icon: '🌧', prodMult: 0.97, moraleMod: -3, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    storm:   { id: 'storm',   landName: '骤雨', oceanName: '深海浊流', icon: '⛈', prodMult: 0.90, moraleMod: -6, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    drought: { id: 'drought', landName: '旱情', oceanName: '贫营养期', icon: '🏜', prodMult: 0.93, moraleMod: -4, isSunny: true,  isWet: false, isDrought: true,  isCold: false },
    snow:    { id: 'snow',    landName: '霜雪', oceanName: '深海寒流', icon: '❄',  prodMult: 0.88, moraleMod: -5, isSunny: false, isWet: false, isDrought: false, isCold: true  }
  };

  const RAID_TEMPLATES = {
    land: [
      { id: 'bandits',  name: '商路流寇',     power: 24, zone: 'harbor',   loot: { gold: 75, food: 80, copper: 28 }, sprite: 'spr_raider_land' },
      { id: 'raiders',  name: '青铜掠夺轻骑', power: 44, zone: 'frontier', loot: { gold: 130, copper: 55, tin: 38 }, sprite: 'spr_raider_land' },
      { id: 'warband',  name: '敌邦攻城前锋', power: 68, zone: 'acropolis', loot: { gold: 210, copper: 75, tin: 60, bronze: 10 }, sprite: 'spr_raider_land' }
    ],
    ocean: [
      { id: 'sharks',   name: '商道掠袭礁贼', power: 24, zone: 'harbor',   loot: { gold: 75, food: 85, copper: 28 }, sprite: 'spr_raider_ocean' },
      { id: 'raiders',  name: '深沟劫掠蟹团', power: 44, zone: 'frontier', loot: { gold: 130, copper: 55, tin: 38 }, sprite: 'spr_raider_ocean' },
      { id: 'warband',  name: '敌礁攻城先遣队', power: 68, zone: 'acropolis', loot: { gold: 210, copper: 75, tin: 60, bronze: 10 }, sprite: 'spr_raider_ocean' }
    ]
  };

  // =========================================================================
  // 10. 族群风貌映射（水栖硬科幻零干陆词 + 陆地真菌/食肉/植物/鸟类适配）
  // =========================================================================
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

    const craftNames = {};
    const craftDescs = {};
    for (const c of CRAFT_RESOURCES) {
      craftNames[c.id] = isAquatic ? c.oceanName : c.defaultName;
      craftDescs[c.id] = isAquatic ? c.oceanDesc : c.desc;
    }

    const buildingNames = {};
    const buildingDescs = {};
    const buildingShortFx = {};
    for (const b of BUILDINGS) {
      buildingNames[b.id] = isAquatic ? b.oceanName : b.defaultName;
      buildingDescs[b.id] = isAquatic ? b.oceanDesc : b.desc;
      buildingShortFx[b.id] = isAquatic ? b.oceanShort : b.effectShort;
    }
    if (!isAquatic) {
      if (isFungi) {
        buildingNames.mudbrick_house = '菌砖巢居';
        buildingNames.irrigated_estate = '菌肥庄园';
      } else if (isPlant) {
        buildingNames.mudbrick_house = '林廊民居';
      } else if (isAvian) {
        buildingNames.mudbrick_house = '高台民居';
      }
    }

    const jobNames = {};
    const jobDescs = {};
    for (const j of JOBS) {
      jobNames[j.id] = isAquatic ? j.oceanName : j.defaultName;
      jobDescs[j.id] = isAquatic ? j.oceanDesc : j.desc;
    }
    if (!isAquatic) {
      if (isFungi) jobNames.farmer = '育菌农';
      else if (isCarnivore) jobNames.farmer = '牧猎农';
      else if (isPlant) jobNames.farmer = '育土农';
    }

    const zoneNames = {};
    const zoneHints = {};
    for (const z of ZONES) {
      zoneNames[z.id] = isAquatic ? z.oceanName : z.defaultName;
      zoneHints[z.id] = isAquatic ? z.oceanHint : z.hint;
    }

    const manualLabels = {
      food: isAquatic ? '采收藻贝' : (isFungi ? '采收菌粮' : (isCarnivore ? '围猎补粮' : '巡田收粮')),
      lumber: isAquatic ? '割巨藻木' : (isPlant ? '采收韧木' : '采伐原木'),
      stone: isAquatic ? '采玄武礁' : '开采石料',
      ore: isAquatic ? '采热泉矿' : '掘铜锡矿'
    };

    return {
      theme: isAquatic ? 'ocean' : 'land',
      isAquatic,
      isFungi,
      isCarnivore,
      isPlant,
      isAvian,
      wonderName: isAquatic ? WONDER_INFO.oceanName : WONDER_INFO.landName,
      wonderSubtitle: isAquatic ? WONDER_INFO.oceanSubtitle : WONDER_INFO.landSubtitle,
      cityTitleSuffix: isAquatic ? '礁邦' : '城邦',
      mapOverviewKey: isAquatic ? 'map_bronze_overview_ocean' : 'map_bronze_overview_land',
      resNames,
      resDescs,
      craftNames,
      craftDescs,
      buildingNames,
      buildingDescs,
      buildingShortFx,
      jobNames,
      jobDescs,
      zoneNames,
      zoneHints,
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

  function getWonderStageDisplay(stageObj, profile) {
    if (!stageObj) return { stage: 0, name: '', desc: '', rewardTag: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      stage: stageObj.stage,
      name: (isAq && stageObj.oceanName) || stageObj.name,
      desc: (isAq && stageObj.oceanDesc) || stageObj.desc,
      rewardTag: (isAq && stageObj.oceanRewardTag) || stageObj.rewardTag
    };
  }

  function getGovDisplay(gov, profile) {
    if (!gov) return { id: '', name: '', shortTag: '', pros: '', cons: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: gov.id,
      name: (isAq && gov.oceanName) || gov.name,
      shortTag: (isAq && gov.oceanShortTag) || gov.shortTag || '',
      pros: (isAq && gov.oceanPros) || gov.pros,
      cons: (isAq && gov.oceanCons) || gov.cons
    };
  }

  function getNeighborDisplay(nb, profile) {
    if (!nb) return { id: '', name: '', specialty: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: nb.id,
      name: (isAq && nb.oceanName) || nb.name,
      specialty: (isAq && nb.oceanSpecialty) || nb.specialty
    };
  }

  function getDoctrineForkDisplay(fork, profile) {
    if (!fork) return { id: '', title: '', subtitle: '', choices: [] };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: fork.id,
      act: fork.act,
      unlockTech: fork.unlockTech,
      title: (isAq && fork.oceanTitle) || fork.title,
      subtitle: fork.subtitle || '',
      choices: (fork.choices || []).map(c => getDoctrineChoiceDisplay(c, profile))
    };
  }

  function getDoctrineChoiceDisplay(ch, profile) {
    if (!ch) return { id: '', name: '', shortStat: '', flawShort: '', desc: '', mods: {} };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: ch.id,
      name: (isAq && ch.oceanName) || ch.name,
      shortStat: (isAq && ch.oceanShortStat) || ch.shortStat,
      flawShort: (isAq && ch.oceanFlawShort) || ch.flawShort,
      desc: (isAq && ch.oceanDesc) || ch.desc,
      mods: ch.mods || {}
    };
  }

  function getDilemmaEventDisplay(ev, profile) {
    if (!ev) return null;
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: ev.id,
      title: (isAq && ev.oceanTitle) || ev.title,
      tag: (isAq && ev.oceanTag) || ev.tag,
      desc: (isAq && ev.oceanDesc) || ev.desc,
      choices: (ev.choices || []).map(ch => ({
        ...ch,
        label: (isAq && ch.oceanLabel) || ch.label,
        hint: (isAq && ch.oceanHint) || ch.hint,
        log: (isAq && ch.oceanLog) || ch.log
      }))
    };
  }

  // =========================================================================
  // 11. 23 物种 + 9 类群 + 6 地形 + 早期印记 + 石器传承 完整数值引擎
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
      lumberMult: 1.0,
      stoneMult: 1.0,
      oreMult: 1.0,
      goldMult: 1.0,
      knowledgeMult: 1.0,
      gatherClickMult: 1.0,

      craftMult: 1.0,
      bronzeCraftMult: 1.0,
      brickCraftMult: 1.0,
      linenCraftMult: 1.0,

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

    // ----- A. 9 类群共性 -----
    switch (genus.id) {
      case 'humanoid':
        mods.craftMult *= 1.06;
        mods.buildCostMult *= 0.96;
        mods.terrainPenaltyImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '铸造效率 +6%、建造省 4%，免疫不利地形减产', 'pos');
        break;
      case 'carnivora':
        mods.armyPowerMult *= 1.16;
        mods.raidLootMult *= 1.18;
        mods.snowImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '军团战力 +16%、掠夺战利品 +18%，风雪天不减速', 'pos');
        break;
      case 'reptilian':
        mods.foodConsumeMult *= 0.85;
        mods.raidLossMult *= 0.85;
        pushFx('类群共性', genus.sharedTrait.name, '人口口粮消耗 -15%，遭袭损失 -15%', 'pos');
        break;
      case 'avian':
        mods.stoneBuildCostMult *= 0.88;
        mods.raidWarnMult *= 2.0;
        pushFx('类群共性', genus.sharedTrait.name, '城建石料花费 -12%，外敌袭扰预警时间翻倍', 'pos');
        break;
      case 'insectoid':
        mods.costScaleDelta -= 0.01;
        mods.overcrowdMoralePenaltyMult *= 0.5;
        pushFx('类群共性', genus.sharedTrait.name, '建筑涨价指数 -0.01，大城拥挤士气压力减半', 'pos');
        break;
      case 'aquatic_symbiotic':
        mods.foodMult *= 1.12;
        mods.craftMult *= 1.06;
        pushFx('类群共性', genus.sharedTrait.name, '藻贝产粮 +12%、深海精炼效率 +6%，免疫浊流士气减益', 'pos');
        break;
      case 'amphibian':
        mods.foodMult *= 1.10;
        mods.tradeVolumeMult *= 1.12;
        mods.gatherClickMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '粮产 +10%、商路运量 +12%，亲手采集 +12%', 'pos');
        break;
      case 'plant':
        mods.foodConsumeMult *= 0.80;
        mods.sappyStoneRate += 0.10;
        pushFx('类群共性', genus.sharedTrait.name, '口粮需求 -20%，根系矿化附带稳定石料产出', 'pos');
        break;
      case 'fungi':
        mods.spoilageMult *= 0.70;
        mods.fungiCompostBonus = true;
        mods.farmMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '菌肥循环令庄园额外产粮 +12%，余粮腐败 -30%', 'pos');
        break;
    }

    // ----- B. 23 物种专属（2 正 + 1 负） -----
    switch (sp.id) {
      case 'homo_sapiens':
        mods.techCostMult *= 0.95;
        mods.buildCostMult *= 0.96;
        mods.allProdMult *= 1.04;
        mods.moraleBonus += 3;
        mods.armyPowerMult *= 0.90;
        pushFx('种族优点', '善于创造', '科技花费 -5%，建筑造价 -4%', 'pos');
        pushFx('种族优点', '适应力强', '全邦产出 +4%，基础士气 +3%', 'pos');
        pushFx('种族短板', '想法太多', '军团战力 -10%', 'neg');
        break;
      case 'homo_borealis':
        mods.winterPenaltyMult *= 0.50;
        mods.stoneMult *= 1.20;
        mods.oreMult *= 1.14;
        mods.bronzeCraftMult *= 1.08;
        mods.foodConsumeMult *= 1.15;
        pushFx('种族优点', '耐寒体格', '冬季减产减半，采石 +20%、采矿 +14%', 'pos');
        pushFx('种族优点', '打磨老手', '青铜铸造效率 +8%', 'pos');
        pushFx('种族短板', '饭量大', '全邦口粮消耗 +15%', 'neg');
        break;
      case 'lupine':
        mods.armyPowerMult *= 1.25;
        mods.tradeVolumeMult *= 1.18;
        mods.raidLootMult *= 1.20;
        mods.farmMult *= 0.85;
        pushFx('种族优点', '狼群围猎', '军团战力 +25%，奇袭战利品 +20%', 'pos');
        pushFx('种族优点', '长途奔袭', '城邦商路运量 +18%', 'pos');
        pushFx('种族短板', '只爱吃肉', '庄园农产 -15%', 'neg');
        break;
      case 'felid':
        mods.winterStormProdMult *= 1.22;
        mods.craftMult *= 1.06;
        mods.knowledgeMult *= 1.10;
        mods.lumberMult *= 0.88;
        mods.stoneMult *= 0.88;
        pushFx('种族优点', '寒冬敏锐', '寒冬与阴雨骤雨期全产出 +22%', 'pos');
        pushFx('种族优点', '手巧好奇', '精炼效率 +6%，知识产出 +10%', 'pos');
        pushFx('种族短板', '不爱苦力', '伐木与采石速度 -12%', 'neg');
        break;
      case 'gecko':
        mods.raidLossMult *= 0.65;
        mods.stoneMult *= 1.14;
        mods.oreMult *= 1.14;
        mods.craftMult *= 1.06;
        mods.winterPenaltyMult *= 1.40;
        mods.summerProdBonus += 0.10;
        pushFx('种族优点', '变色伪装', '遭袭资源损失 -35%', 'pos');
        pushFx('种族优点', '飞檐走壁', '采石采矿 +14%，精炼效率 +6%', 'pos');
        pushFx('种族短板', '冷血怕冻', '冬季减产加重（夏季炎热反增 +10%）', 'neg');
        break;
      case 'tortoisan':
        mods.raidLossMult *= 0.55;
        mods.capMult *= 1.20;
        mods.knowledgeMult *= 1.12;
        mods.popGrowthMult *= 0.85;
        mods.queueSpeedMult *= 0.85;
        pushFx('种族优点', '厚重龟壳', '遭袭损失 -45%，全城邦库容 +20%', 'pos');
        pushFx('种族优点', '长寿积累', '典籍知识产出 +12%', 'pos');
        pushFx('种族短板', '慢性子', '人口增长与队列速度 -15%', 'neg');
        break;
      case 'corvid':
        mods.knowledgeCapMult *= 1.16;
        mods.knowledgeMult *= 1.08;
        mods.spoilageMult *= 0.50;
        mods.craftMult *= 1.06;
        mods.goldMult *= 1.08;
        mods.raidLossMult *= 1.18;
        pushFx('种族优点', '爱攒余粮', '知识上限 +16%、知识产出 +8%，粮仓腐败减半，国库税收 +8%', 'pos');
        pushFx('种族优点', '巧嘴造物', '精炼效率 +6%', 'pos');
        pushFx('种族短板', '骨头较脆', '遭袭损失 +18%', 'neg');
        break;
      case 'pterosaur':
        mods.tradeVolumeMult *= 1.22;
        mods.tradeDiscountMult *= 0.90;
        mods.allProdMult *= 1.04;
        mods.moraleBonus += 3;
        mods.oreMult *= 0.84;
        mods.stoneMult *= 0.88;
        pushFx('种族优点', '乘风滑翔', '被动商路运量 +22%、采购优惠 10%', 'pos');
        pushFx('种族优点', '高氧肺活量', '全局产出 +4%，士气 +3%', 'pos');
        pushFx('种族短板', '怕钻山洞', '采石 -12%，铜锡采掘 -16%', 'neg');
        break;
      case 'antid':
        mods.popGrowthMult *= 1.30;
        mods.stoneMult *= 1.20;
        mods.oreMult *= 1.20;
        mods.buildCostMult *= 0.96;
        mods.techCostMult *= 1.12;
        pushFx('种族优点', '极速繁殖', '人口增长速度 +30%', 'pos');
        pushFx('种族优点', '擅长挖洞', '采石与铜锡采矿 +20%、造价 -4%', 'pos');
        pushFx('种族短板', '按部就班', '科技研究花费 +12%', 'neg');
        break;
      case 'mantis':
        mods.bronzeCraftMult *= 1.10;
        mods.armyPowerMult *= 1.25;
        mods.raidLootMult *= 1.25;
        mods.housingCapMult *= 0.88;
        pushFx('种族优点', '快刀前肢', '青铜铸造效率 +10%，军团战力 +25%', 'pos');
        pushFx('种族优点', '以战养战', '奇袭与击退战利品 +25%', 'pos');
        pushFx('种族短板', '独来独往', '民居人口上限 -12%', 'neg');
        break;
      case 'octigoran':
        mods.queueCapBonus = Math.max(mods.queueCapBonus, 2);
        mods.craftMult *= 1.08;
        mods.knowledgeMult *= 1.10;
        mods.fireSmeltCostMult *= 1.10;
        pushFx('种族优点', '八腕多开', '建造队列上限 +2（总计 7 格），精炼效率 +8%', 'pos');
        pushFx('种族优点', '变色交流', '潮汐铭典产出 +10%', 'pos');
        pushFx('种族短板', '离不开水', '深海超高温熔铸设施与工艺多花 10%', 'neg');
        break;
      case 'chlorosalamander':
        mods.sunnyFoodConsumeMult *= 0.72;
        mods.raidLossMult *= 0.60;
        mods.cloudyRainProdMult *= 0.85;
        pushFx('种族优点', '晒太阳顶饿', '晴朗天气口粮消耗 -28%', 'pos');
        pushFx('种族优点', '断肢再生', '遭袭损失 -40%', 'pos');
        pushFx('种族短板', '怕阴雨天', '阴雨或霜雪天产出 -15%', 'neg');
        break;
      case 'teuthid':
        mods.winterStormProdMult *= 1.16;
        mods.knowledgeMult *= 1.12;
        mods.armyPowerMult *= 1.20;
        mods.raidLossMult *= 1.20;
        pushFx('种族优点', '微光敏锐', '寒冬与深海浊流期产出 +16%，潮汐铭典 +12%', 'pos');
        pushFx('种族优点', '成群结队', '礁甲军团战力 +20%', 'pos');
        pushFx('种族短板', '身子软', '遭袭损失 +20%', 'neg');
        break;
      case 'carcinid':
        mods.raidLossMult *= 0.65;
        mods.armyPowerMult *= 1.18;
        mods.buildCostMult *= 0.96;
        mods.tradeVolumeMult *= 0.90;
        pushFx('种族优点', '重甲护身', '遭袭损失 -35%，礁甲战力 +18%', 'pos');
        pushFx('种族优点', '潮汐筑巢', '全城建造价 -4%', 'pos');
        pushFx('种族短板', '横着走路', '商路运量 -10%', 'neg');
        break;
      case 'arachnid':
        mods.linenCraftMult *= 1.12;
        mods.craftMult *= 1.05;
        mods.armyPowerMult *= 1.15;
        mods.winterPenaltyMult *= 1.35;
        pushFx('种族优点', '丝线巧手', '精纺织物效率 +12%，全局精炼效率 +5%', 'pos');
        pushFx('种族优点', '耐心伏击', '军团战力 +15%', 'pos');
        pushFx('种族短板', '怕冷', '冬季减产额外加重', 'neg');
        break;
      case 'cetacean':
        mods.knowledgeMult *= 1.14;
        mods.tradeVolumeMult *= 1.22;
        mods.goldMult *= 1.10;
        mods.lumberMult *= 0.80;
        mods.stoneMult *= 0.80;
        pushFx('种族优点', '远距歌声', '潮汐铭典产出 +14%', 'pos');
        pushFx('种族优点', '大海为家', '洋流商路运量 +22%，珠贝税收 +10%', 'pos');
        pushFx('种族短板', '上不了岸', '采藻与采掘礁石效率 -20%', 'neg');
        break;
      case 'laminarian':
        mods.raidLossMult *= 0.70;
        mods.weatherPenaltyMult *= 0.70;
        mods.popGrowthMult *= 1.18;
        mods.tradeVolumeMult *= 0.85;
        pushFx('种族优点', '潮汐感知', '恶劣海况与袭扰损失 -30%', 'pos');
        pushFx('种族优点', '连成一片', '人口增长速度 +18%', 'pos');
        pushFx('种族短板', '扎根海底', '外贸商路运量 -15%', 'neg');
        break;
      case 'arborean':
        mods.capMult *= 1.15;
        mods.sappyStoneRate += 0.12;
        mods.knowledgeMult *= 1.14;
        mods.popGrowthMult *= 0.78;
        pushFx('种族优点', '根系连网', '全城邦库容 +15%，根系稳定产出石料', 'pos');
        pushFx('种族优点', '活得极久', '典籍知识产出 +14%', 'pos');
        pushFx('种族短板', '长得太慢', '人口增长速度 -22%', 'neg');
        break;
      case 'cactoid':
        mods.droughtFoodConsumeMult *= 0.65;
        mods.raidLossMult *= 0.70;
        mods.rainProdMult *= 0.82;
        pushFx('种族优点', '储水', '干旱天气口粮消耗 -35%', 'pos');
        pushFx('种族优点', '刺甲', '遭袭损失 -30%', 'pos');
        pushFx('种族短板', '怕涝', '降雨与骤雨天产出 -18%', 'neg');
        break;
      case 'dionaean':
        mods.armyPowerMult *= 1.20;
        mods.foodMult *= 1.12;
        mods.tradeVolumeMult *= 0.85;
        pushFx('种族优点', '电信号', '军团与守城战力 +20%', 'pos');
        pushFx('种族优点', '捕食补给', '全粮食产出 +12%', 'pos');
        pushFx('种族短板', '扎根不动', '远途商路运量 -15%', 'neg');
        break;
      case 'lichenoid':
        mods.winterImmune = true;
        mods.droughtImmune = true;
        mods.stoneMult *= 1.20;
        mods.oreMult *= 1.14;
        mods.stoneToFoodBonus = true;
        mods.popGrowthMult *= 0.86;
        pushFx('种族优点', '耐寒耐旱', '冬季与旱情完全不减产', 'pos');
        pushFx('种族优点', '溶石成土', '采石 +20%、采矿 +14%，矿工顺带化岩肥土产粮', 'pos');
        pushFx('种族短板', '长得极慢', '人口增长速度 -14%', 'neg');
        break;
      case 'mycelial':
        mods.knowledgeMult *= 1.12;
        mods.allProdMult *= 1.04;
        mods.spoilageMult *= 0.70;
        mods.sunnyDayProdMult *= 0.85;
        pushFx('种族优点', '全身相连', '典籍知识 +12%，全邦协作 +4%', 'pos');
        pushFx('种族优点', '分解万物', '余粮腐败额外 -30%', 'pos');
        pushFx('种族短板', '见不得光', '夏季与晴朗天产出 -15%（阴雨与冬季正常）', 'neg');
        break;
      case 'agaric':
        mods.popGrowthMult *= 1.25;
        mods.foodMult *= 1.12;
        mods.tradeVolumeMult *= 1.10;
        mods.knowledgeMult *= 0.86;
        pushFx('种族优点', '孢子云', '人口增长 +25%，商贸扩散 +10%', 'pos');
        pushFx('种族优点', '分解一切', '全粮食产出 +12%', 'pos');
        pushFx('种族短板', '不耐久', '知识积累 -14%', 'neg');
        break;
    }

    // ----- C. 6 大落脚地形 -----
    const applyHabPenalty = !mods.terrainPenaltyImmune;
    switch (hab.id) {
      case 'valley':
        mods.farmMult *= 1.15;
        mods.buildCostMult *= 0.96;
        pushFx('落脚地形', hab.name, isAq ? '藻庄产出 +15%，礁邦造价 -4%' : '庄园粮产 +15%，城建造价 -4%', 'env');
        break;
      case 'coastal':
        mods.tradeVolumeMult *= 1.15;
        mods.oreMult *= 1.10;
        mods.foodMult *= 1.08;
        pushFx('落脚地形', hab.name, isAq ? '洋流商路运量 +15%、热泉矿脉 +10%、藻贝 +8%' : '水运商路运量 +15%、沿岸矿脉 +10%、渔粮 +8%', 'env');
        break;
      case 'highland':
        mods.oreMult *= 1.18;
        mods.stoneMult *= 1.12;
        if (applyHabPenalty) mods.farmMult *= 0.90;
        pushFx('落脚地形', hab.name, `${isAq ? '铜锡采矿 +18%、采礁 +12%' : '铜锡采矿 +18%、采石 +12%'}${applyHabPenalty ? (isAq ? '；藻产 -10%' : '；农产 -10%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'savanna':
        mods.armyPowerMult *= 1.15;
        mods.farmMult *= 1.10;
        if (applyHabPenalty) mods.lumberMult *= 0.82;
        pushFx('落脚地形', hab.name, `${isAq ? '军力 +15%、藻产 +10%' : '军力 +15%、农产 +10%'}${applyHabPenalty ? (isAq ? '；采藻 -18%' : '；伐木 -18%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'taiga':
        mods.popGrowthMult *= 1.20;
        mods.lumberMult *= 1.14;
        mods.winterExtraCold = applyHabPenalty;
        pushFx('落脚地形', hab.name, isAq ? '人口增长 +20%、割藻 +14%（寒流更长）' : '人口增长 +20%、伐木 +14%（寒季更长）', 'env');
        break;
      case 'desert':
        mods.stoneMult *= 1.18;
        mods.goldMult *= 1.08;
        mods.droughtChanceBonus += 0.25;
        if (applyHabPenalty) mods.lumberMult *= 0.78;
        pushFx('落脚地形', hab.name, `${isAq ? '采礁 +18%、商税 +8%' : '采石 +18%、商税 +8%'}${applyHabPenalty ? (isAq ? '；藻原稀疏 -22%' : '；林稀伐木 -22%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
    }

    // ----- D. 史前早期印记 -----
    if (imprintIds.includes('fluid_membrane')) {
      mods.allProdMult *= 1.04;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '柔软薄皮', '全邦采集产出 +4%，亲手采集 +12%', 'pos');
    }
    if (imprintIds.includes('silicate_wall')) {
      mods.capMult *= 1.12;
      mods.raidLossMult *= 0.85;
      pushFx('史前印记', '坚硬外壳', isAq ? '全礁邦库容 +12%，遭袭损失 -15%' : '全城邦库容 +12%，遭袭损失 -15%', 'pos');
    }
    if (imprintIds.includes('chemosynthesis')) {
      mods.winterImmune = true;
      mods.stoneMult *= 1.08;
      mods.oreMult *= 1.10;
      pushFx('史前印记', '化能合成', isAq ? '寒流不减产，采礁 +8%、铜锡采掘 +10%' : '寒冬不减产，采石 +8%、铜锡采掘 +10%', 'pos');
    }
    if (imprintIds.includes('heterotrophy')) {
      mods.armyPowerMult *= 1.12;
      mods.raidLootMult *= 1.15;
      mods.gatherClickMult *= 1.15;
      pushFx('史前印记', '异养吞食', '军团战力 +12%、掠夺收益 +15%、亲手采集 +15%', 'pos');
    }

    // ----- E. 史前渡劫与石器传承 -----
    if (crises.length > 0) {
      const mBonus = Math.min(4, crises.length * 1);
      mods.moraleBonus += mBonus;
      pushFx('史前历练', `熬过 ${crises.length} 场大危机`, `远古血脉的坚韧：基础士气 +${mBonus}%`, 'env');
    }
    if (origin && origin.era1WonderStage >= 4) {
      mods.allProdMult *= 1.03;
      mods.moraleBonus += 2;
      pushFx('石器传承', origin.era1WonderName || (isAq ? '潮汐玄武巨碑' : '巨石星阵'), '继承石器奇观荣光：全局产出 +3%、基础士气 +2%', 'pos');
    }

    return mods;
  }

  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));
  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));
  const GOV_BY_ID = Object.fromEntries(GOVERNMENTS.map(g => [g.id, g]));
  const NEIGHBOR_BY_ID = Object.fromEntries(NEIGHBORS.map(n => [n.id, n]));
  const DOCTRINE_BY_ID = Object.fromEntries(DOCTRINES.map(d => [d.id, d]));
  const DOCTRINE_CHOICE_BY_ID = {};
  for (const fork of DOCTRINES) {
    for (const ch of fork.choices) DOCTRINE_CHOICE_BY_ID[ch.id] = { forkId: fork.id, ...ch };
  }
  const DILEMMA_BY_ID = Object.fromEntries(DILEMMA_EVENTS.map(e => [e.id, e]));

  function isZoneUnlocked(zoneId, state) {
    if (!zoneId || zoneId === 'overview') return true;
    if (zoneId === 'acropolis' || zoneId === 'foundry') return true;
    const rule = ZONE_UNLOCK_RULES[zoneId];
    if (!rule) return false;
    if (!rule.techId) return true;
    return !!(state && state.techs && state.techs[rule.techId]);
  }

  function getZoneDisplayName(zoneId, state, profile) {
    const isAq = !!(profile && profile.isAquatic);
    if (!isZoneUnlocked(zoneId, state)) {
      const rule = ZONE_UNLOCK_RULES[zoneId];
      if (rule) return isAq ? rule.oceanWildLabel : rule.wildLabel;
    }
    return (profile && profile.zoneNames && profile.zoneNames[zoneId])
      || (ZONE_BY_ID[zoneId] && (isAq ? ZONE_BY_ID[zoneId].oceanName : ZONE_BY_ID[zoneId].defaultName))
      || zoneId;
  }

  function getZoneUnlockInfo(zoneId, profile) {
    const rule = ZONE_UNLOCK_RULES[zoneId] || {
      techId: null,
      wildLabel: '待开辟区域',
      oceanWildLabel: '待开辟海域',
      wildHint: '尚未开辟的城邦周边区域',
      oceanWildHint: '尚未开辟的礁邦周边海域'
    };
    const isAq = !!(profile && profile.isAquatic);
    const tech = rule.techId ? TECH_BY_ID[rule.techId] : null;
    const reqTechName = tech ? getTechDisplay(tech, profile).name : '';
    const zoneName = (profile && profile.zoneNames && profile.zoneNames[zoneId])
      || (ZONE_BY_ID[zoneId] && (isAq ? ZONE_BY_ID[zoneId].oceanName : ZONE_BY_ID[zoneId].defaultName))
      || zoneId;
    return {
      zoneId,
      requiredTechId: rule.techId || null,
      requiredTechName: reqTechName,
      zoneName,
      wildLabel: isAq ? rule.oceanWildLabel : rule.wildLabel,
      wildHint: isAq ? rule.oceanWildHint : rule.wildHint,
      unlockHint: reqTechName ? `研究「${reqTechName}」后可开辟${zoneName}` : '',
      lockedToast: reqTechName ? `尚未开辟「${zoneName}」：请先研究「${reqTechName}」` : ''
    };
  }

  window.STARFIRE_BRONZE_DATA = {
    ZONES,
    ZONE_BY_ID,
    ZONE_UNLOCK_RULES,
    TECH_UNLOCKS_ZONE,
    BASE_RESOURCES,
    BASE_RES_BY_ID,
    CRAFT_RESOURCES,
    CRAFT_RES_BY_ID,
    JOBS,
    JOB_BY_ID,
    BUILDINGS,
    BUILDING_BY_ID,
    ACT_META,
    TECHS,
    TECH_BY_ID,
    WONDER_INFO,
    WONDER_STAGES,
    GOVERNMENTS,
    GOV_BY_ID,
    NEIGHBORS,
    NEIGHBOR_BY_ID,
    DOCTRINES,
    DOCTRINE_BY_ID,
    DOCTRINE_CHOICE_BY_ID,
    DILEMMA_EVENTS,
    DILEMMA_BY_ID,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    SECONDS_PER_SEASON,
    SEASONS,
    WEATHERS,
    RAID_TEMPLATES,
    getTribeProfile,
    getTechDisplay,
    getWonderStageDisplay,
    getGovDisplay,
    getNeighborDisplay,
    getDoctrineForkDisplay,
    getDoctrineChoiceDisplay,
    getDilemmaEventDisplay,
    computeTraitModifiers,
    isZoneUnlocked,
    getZoneDisplayName,
    getZoneUnlockInfo
  };
})();
