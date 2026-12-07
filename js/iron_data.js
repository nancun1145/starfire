// 星火 · 第 3 时代（铁器时代 · 帝国与机械黎明）核心数据表、特质修正引擎与族群风貌映射
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;

  // =========================================================================
  // 1. 区域定义（总览五区坐标与渐进解锁规则）
  // =========================================================================
  const ZONES = [
    {
      id: 'capital',
      defaultName: '帝国王都',
      oceanName: '裂谷帝都',
      overviewPos: [208, 114],
      hotspotR: 35,
      hint: '帝国中枢、连栋公寓、帝国铸币厂与星仪灯塔奇观圣基',
      oceanHint: '深海帝国中枢、钢骨礁厦、深海铭币署与观测穹顶奇观基座'
    },
    {
      id: 'steelworks',
      defaultName: '钢铁工区',
      oceanName: '裂谷熔铸区',
      overviewPos: [98, 72],
      hotspotR: 32,
      hint: '深井铁矿、煤矿竖井、双轴鼓风高炉、水泥磨坊、玻璃工坊与蒸汽锅炉',
      oceanHint: '裂谷铁矿井、热泉硫碳井、双轴热泉高炉、火山灰磨室、晶镜熔室与热泉压气机'
    },
    {
      id: 'estate',
      defaultName: '水车庄园',
      oceanName: '潮汐藻园',
      overviewPos: [96, 166],
      hotspotR: 32,
      hint: '水车磨坊动力站、铁犁大农场与铁箍粮仓',
      oceanHint: '潮汐轮机动力站、深海轮作藻园与钢骨保鲜仓'
    },
    {
      id: 'citadel',
      defaultName: '铁壁要塞',
      oceanName: '深海钢堡',
      overviewPos: [320, 70],
      hotspotR: 32,
      hint: '铁壁要塞、战地医馆、帝国大港与周边三行省前线枢纽',
      oceanHint: '深海钢堡、深海疗愈舱、洋流总港与周边三海省前线枢纽'
    },
    {
      id: 'academy',
      defaultName: '帝国学院',
      oceanName: '深海博物院',
      overviewPos: [320, 166],
      hotspotR: 32,
      hint: '帝国学院、光学观星台、帝国印书坊与科学仪枢',
      oceanHint: '深海博物总院、晶镜观潮台、声纹铭印厅与深海仪枢'
    }
  ];

  // 开局仅开放 capital 与 steelworks，其余 3 区随关键科技渐进解锁
  const ZONE_UNLOCK_RULES = {
    capital: {
      techId: null,
      wildLabel: '帝国王都',
      oceanWildLabel: '裂谷帝都',
      wildHint: '初具气象的铁器中枢，营建石屋、改革铸币与擘画帝制',
      oceanWildHint: '初具气象的深海帝都中枢，营建礁居、改革铭币与擘画海国'
    },
    steelworks: {
      techId: null,
      wildLabel: '初期锻铁坪',
      oceanWildLabel: '初期裂谷铸坪',
      wildHint: '临近赤铁矿脉的工坊坡地，掌握块炼熟铁后即可开井建炉',
      oceanWildHint: '紧邻黑烟囱铁砂脉的深海礁坪，掌握裂谷淬铁后即可开井建腔'
    },
    estate: {
      techId: 'iron_plough',
      wildLabel: '待垦溪谷 · 沃土荒坪',
      oceanWildLabel: '待垦海谷 · 强流浅坪',
      wildHint: '水脉丰沛的肥沃溪谷，备齐重型铁犁后即可开辟大农场与动力站',
      oceanWildHint: '暖流与矿质丰沛的海底宽谷，备齐熟铁耕耙后即可开辟轮作藻园与轮机站'
    },
    citadel: {
      techId: 'iron_infantry',
      wildLabel: '边境铁岭 · 未建防线',
      oceanWildLabel: '裂谷外脊 · 未建海防',
      wildHint: '通往周边三大行省的险要关隘，编成铁甲军团后即可筑堡经略四方',
      oceanWildHint: '连通周边三大海省的深海隘口，组建钢甲卫团后即可设堡经略四海'
    },
    academy: {
      techId: 'imperial_academy',
      wildLabel: '静谧星丘 · 学者草庐',
      oceanWildLabel: '沉静海山 · 观测礁坪',
      wildHint: '视野开阔的高岗，立起帝国学院后即可汇聚观星台与印书坊协同科研',
      oceanWildHint: '水流澄澈的深海孤山，立起深海博物院后即可汇聚观潮台与铭印厅协同科研'
    }
  };

  const TECH_UNLOCKS_ZONE = {
    iron_plough: 'estate',
    iron_infantry: 'citadel',
    imperial_academy: 'academy'
  };

  // =========================================================================
  // 2. 资源体系（7 基础 + 4 工业/精炼成品）
  // =========================================================================
  const BASE_RESOURCES = [
    {
      id: 'food',
      defaultName: '粮产',
      oceanName: '轮作藻贝',
      desc: '铁犁大农场与磨坊收成，维系庞大帝国人口与稳步增长。',
      oceanDesc: '深海轮作藻园与潮汐礁坪培育的巨藻与贝肉，维系深海帝国人口。',
      color: '#15803d', barCls: 'bg-emerald-600', textCls: 'text-emerald-800',
      baseCap: 260, initialUnlocked: true, tradeable: true,
      marketBuy: 1.50, marketSell: 0.38, routeVol: 3.2
    },
    {
      id: 'lumber',
      defaultName: '原木',
      oceanName: '巨藻深木',
      desc: '林区与锯木厂供给，用于早期高炉燃料、矿井支护与建筑。',
      oceanDesc: '高密硬化深海巨藻茎柱，用于早期热泉高炉供能配材、井道支护与建材。',
      color: '#92400e', barCls: 'bg-amber-700', textCls: 'text-amber-900',
      baseCap: 220, initialUnlocked: true, tradeable: true,
      marketBuy: 1.70, marketSell: 0.42, routeVol: 2.8
    },
    {
      id: 'stone',
      defaultName: '石料',
      oceanName: '玄武岩块',
      desc: '采石与矿坑产出的坚岩，用于水泥搅炼、光学玻璃与城建石基。',
      oceanDesc: '裂谷岩壁采掘的致密玄武岩块，用于火山灰水泥、晶镜砂料与海堡地基。',
      color: '#57534e', barCls: 'bg-stone-600', textCls: 'text-stone-700',
      baseCap: 220, initialUnlocked: true, tradeable: true,
      marketBuy: 2.00, marketSell: 0.50, routeVol: 2.4
    },
    {
      id: 'iron_ore',
      defaultName: '铁矿',
      oceanName: '裂谷铁砂',
      desc: '时代主矿，产自深井铁矿，可由鼓风高炉「增产铁矿模式」稳定增幅。',
      oceanDesc: '深海黑烟囱裂谷沉积的富铁矿砂，可由热泉高炉「铁砂富集模式」稳定增幅。',
      color: '#334155', barCls: 'bg-slate-600', textCls: 'text-slate-800',
      baseCap: 140, initialUnlocked: true, tradeable: true,
      marketBuy: 3.20, marketSell: 0.80, routeVol: 1.6
    },
    {
      id: 'coal',
      defaultName: '煤炭',
      oceanName: '热泉硫碳',
      desc: '高热值燃料与炼钢还原剂，煤矿竖井开采，驱动高炉炼钢、水泥、玻璃与蒸汽锅炉。',
      oceanDesc: '深海热泉裂隙沉积的高能硫碳矿团，驱动热泉高炉炼钢、火山灰反应与压气机。',
      color: '#1e293b', barCls: 'bg-zinc-700', textCls: 'text-zinc-800',
      baseCap: 120, initialUnlocked: false, tradeable: true,
      marketBuy: 3.80, marketSell: 0.95, routeVol: 1.4
    },
    {
      id: 'gold',
      defaultName: '帝国铸币',
      oceanName: '深海铭币',
      desc: '帝国标准铸币国库，源自税收、铸币厂与大港商路，用于采购、募兵与并购行省。',
      oceanDesc: '深海帝国标准合金铭币储备，源自税收、铭币署与洋流总港商路，用于采购、募兵与并购海省。',
      color: '#b45309', barCls: 'bg-amber-500', textCls: 'text-amber-800',
      baseCap: 320, initialUnlocked: true, tradeable: false
    },
    {
      id: 'knowledge',
      defaultName: '学院科学',
      oceanName: '深海博物学',
      desc: '帝国学院、通电观星台与印书坊协同产出的系统科学，受学院与观星台上限严格门控。',
      oceanDesc: '深海博物总院、通电观潮台与声纹铭印厅协同产出的深海科学，受博物上限严格门控。',
      color: '#0f766e', barCls: 'bg-teal-600', textCls: 'text-teal-800',
      baseCap: 140, initialUnlocked: true, tradeable: false
    }
  ];

  const CRAFT_RESOURCES = [
    {
      id: 'iron',
      defaultName: '熟铁锭',
      oceanName: '淬海熟铁',
      textCls: 'text-slate-900',
      unlockTech: 'bloomery_iron',
      workerJob: 'artisan',
      recipe: { iron_ore: 14, lumber: 4 },
      desc: '由块炼与锻坊消耗铁矿与原木锻成的坚韧熟铁，支撑铁犁、兵甲与早期机械。',
      oceanDesc: '在深海热泉淬室中将裂谷铁砂与巨藻深木压锻成的耐蚀熟铁，支撑深海机械与钢堡。'
    },
    {
      id: 'steel',
      defaultName: '精钢锭',
      oceanName: '深海合金钢',
      textCls: 'text-indigo-950',
      unlockTech: 'steel_carburizing',
      workerJob: 'furnace_op',
      recipe: { iron_ore: 16, coal: 6, iron: 2 },
      desc: '主要由双轴鼓风高炉「精钢冶炼模式」严格按料持续炼出（亦可紧急手工渗碳），重工、锅炉与奇观穹架必备。',
      oceanDesc: '主要由双轴热泉高炉「合金钢冶炼模式」严格按料持续炼出（亦可紧急手工压渗），压气机与钢骨穹顶必备。'
    },
    {
      id: 'cement',
      defaultName: '灰浆水泥',
      oceanName: '火山灰水泥',
      textCls: 'text-stone-800',
      unlockTech: 'pozzolan_cement',
      workerJob: 'cement_worker',
      recipe: { stone: 24, coal: 3 },
      desc: '水泥磨坊以石料与煤炭研烧而成的凝硬建材，用于公寓、要塞、大港与奇观巨基。',
      oceanDesc: '火山灰磨室以玄武岩块与硫碳压合而成的水下速凝水泥，用于钢骨礁厦、深海钢堡与穹顶基盘。'
    },
    {
      id: 'glass',
      defaultName: '光学玻璃',
      oceanName: '热泉晶镜',
      textCls: 'text-cyan-900',
      unlockTech: 'glass_blowing',
      workerJob: 'artisan',
      recipe: { stone: 20, coal: 4 },
      desc: '玻璃工坊以石英石砂与高热熔制的透光精镜，用于观星台、科学仪器与旋转灯塔。',
      oceanDesc: '晶镜熔室以高纯矽砂与热泉高温熔铸的深海耐压晶镜，用于观潮台、声呐光核与压力穹壁。'
    }
  ];

  // =========================================================================
  // 3. 人口岗位（10 项，farmer 为默认 ★ 岗位）
  // =========================================================================
  const JOBS = [
    {
      id: 'farmer',
      defaultName: '农夫',
      oceanName: '藻农',
      uncapped: true,
      unlockTech: null,
      desc: '耕作铁犁大农场与庄园产出粮产（新人口默认补位岗位；每人耗粮 0.95/s）。',
      oceanDesc: '照料深海轮作藻园培育轮作藻贝（新人口默认补位岗位；每人耗藻贝 0.95/s）。'
    },
    {
      id: 'lumberjack',
      defaultName: '林木工',
      oceanName: '巨藻采工',
      uncapped: true,
      unlockTech: null,
      desc: '采伐原木供锯木厂成材、矿井支护与早期高炉供能。',
      oceanDesc: '收割硬化巨藻深木供井道支护、深海城建与早期高炉配材。'
    },
    {
      id: 'iron_miner',
      defaultName: '铁矿工',
      oceanName: '裂谷铁矿员',
      uncapped: true,
      unlockTech: null,
      desc: '开采石料与铁矿（高炉增产模式与矿井传动可稳定增幅铁矿）。',
      oceanDesc: '沿海底裂谷采掘玄武岩块与裂谷铁砂（热泉高炉与潮汐传动可稳定增幅）。'
    },
    {
      id: 'coal_miner',
      defaultName: '煤矿工',
      oceanName: '硫碳采矿员',
      uncapped: true,
      unlockTech: 'coal_prospecting',
      desc: '在煤矿竖井采掘煤炭，为高炉炼钢、水泥玻璃与蒸汽锅炉供给燃料。',
      oceanDesc: '在热泉裂隙井采掘高能硫碳，为热泉高炉炼钢、火山灰磨室与压气机供能。'
    },
    {
      id: 'furnace_op',
      defaultName: '高炉炉工',
      oceanName: '热泉炉师',
      uncapped: false,
      unlockTech: 'blast_furnace_tech',
      capBuildings: [{ id: 'blast_furnace', per: 2 }, { id: 'steam_boiler', per: 2 }],
      desc: '操作双轴鼓风高炉与锅炉，每位提升高炉炼钢产出 +3%（最高 +15%）、省燃料 1.5% 并助锻熟铁。',
      oceanDesc: '操控双轴热泉高炉与压气机，每位提升合金钢冶炼 +3%（最高 +15%）、省腔耗 1.5% 并助淬熟铁。'
    },
    {
      id: 'cement_worker',
      defaultName: '水泥工',
      oceanName: '灰浆工',
      uncapped: false,
      unlockTech: 'pozzolan_cement',
      capBuildings: [{ id: 'cement_mill', per: 2 }],
      desc: '在水泥磨坊按配方持续将石料与煤炭制成灰浆水泥（机械传动可提速 +20%）。',
      oceanDesc: '在火山灰磨室按配方持续将玄武岩块与硫碳压合成火山灰水泥（潮汐传动可提速 +20%）。'
    },
    {
      id: 'artisan',
      defaultName: '铁镜工匠',
      oceanName: '铁晶工匠',
      uncapped: false,
      unlockTech: 'bloomery_iron',
      baseCap: 2,
      capBuildings: [{ id: 'glass_foundry', per: 2 }, { id: 'blast_furnace', per: 1 }, { id: 'printing_hall', per: 1 }],
      desc: '按配方自动锻造熟铁锭并吹制光学玻璃（精密工坊机械传动可提速 +18%）。',
      oceanDesc: '按配方自动淬炼深海熟铁并熔制热泉晶镜（精密工室潮汐传动可提速 +18%）。'
    },
    {
      id: 'banker',
      defaultName: '帝国财官',
      oceanName: '铭币财官',
      uncapped: false,
      unlockTech: 'mint_reform',
      capBuildings: [{ id: 'imperial_mint', per: 2 }, { id: 'grand_port', per: 1 }],
      desc: '执掌帝国铸币与行省税账，每位使全帝国税收 +10% 并自产铸币（饥荒时税收加成失效）。',
      oceanDesc: '执掌深海铭币与洋流税账，每位使全海国税收 +10% 并自产铭币（饥荒时税收加成失效）。'
    },
    {
      id: 'scholar',
      defaultName: '学院学者',
      oceanName: '深海博物学者',
      uncapped: false,
      unlockTech: null,
      baseCap: 1,
      capBuildings: [{ id: 'grand_academy', per: 2 }, { id: 'observatory', per: 1 }, { id: 'glass_foundry', per: 1 }, { id: 'imperial_mint', per: 1 }],
      desc: '在帝国学院、观星台、铸币署与工坊实验室协同攻关格物科学，稳定产出学院科学。',
      oceanDesc: '在深海博物总院、观潮台、铭币署与晶镜实验室协同研习格物，稳定产出深海博物学。'
    },
    {
      id: 'soldier',
      defaultName: '铁甲军团',
      oceanName: '钢甲卫团',
      uncapped: false,
      unlockTech: 'iron_infantry',
      capBuildings: [{ id: 'iron_fortress', per: 3 }, { id: 'field_hospital', per: 1 }, { id: 'grand_port', per: 1 }],
      desc: '驻防铁壁要塞、击退外敌，并执行周边行省突袭或铁甲围城占领（每名驻军扣 0.45% 士气）。',
      oceanDesc: '驻守深海钢堡、击退海渊袭扰，并执行周边海省突袭或钢甲围城占领（每名卫团扣 0.45% 士气）。'
    }
  ];

  // =========================================================================
  // 4. 18 座可见建筑（Evolve 级陡峭指数涨价 + 钢筋省水泥 -10% + 钢穹减住房涨价）
  // =========================================================================
  const BUILDINGS = [
    {
      id: 'stone_townhouse', phase: 1, zone: 'capital', isHousing: true,
      defaultName: '石砌连屋', oceanName: '玄武礁居',
      unlockTech: null, baseCost: { lumber: 40, stone: 36 }, costScale: 1.25,
      desc: '规整坚固的帝国石砌连栋民宅，每座提供 +4 人口上限。',
      oceanDesc: '玄武岩拱与巨藻筋加固的深海连栋礁居，每座提供 +4 人口上限。',
      effectShort: '+4 人口上限', oceanShort: '+4 人口上限'
    },
    {
      id: 'grand_insula', phase: 2, zone: 'capital', isHousing: true,
      defaultName: '帝国公寓', oceanName: '多层钢骨礁厦',
      unlockTech: 'iron_rebar', baseCost: { stone: 145, cement: 14, iron: 12, gold: 120 }, costScale: 1.32,
      desc: '钢筋水泥筑成的多层大都会公寓，每座 +9 人口上限、+2% 士气并显著缓解大城拥挤。',
      oceanDesc: '钢骨与火山灰水泥浇筑的多层耐压礁厦，每座 +9 人口上限、+2% 士气并显著缓解拥挤。',
      effectShort: '+9 人口 · 士气 +2%', oceanShort: '+9 人口 · 士气 +2%'
    },
    {
      id: 'watermill_estate', phase: 1, zone: 'estate',
      defaultName: '水车磨坊', oceanName: '潮汐轮机站',
      unlockTech: 'waterwheel_drive', baseCost: { lumber: 78, stone: 70, iron: 6 }, costScale: 1.34,
      desc: '可在「磨粮模式（农夫 +5% & +0.35/s）」与「动力输出模式（+2 MW 机械动力）」之间逐座切换！',
      oceanDesc: '可在「藻贝加工模式（藻农 +5% & +0.35/s）」与「潮汐动力模式（+2 MW 机械动力）」之间逐座切换！',
      effectShort: '磨粮 +5%(+0.35/s) ↔ 动力 +2 MW', oceanShort: '加工 +5%(+0.35/s) ↔ 动力 +2 MW'
    },
    {
      id: 'mechanized_farm', phase: 1, zone: 'estate',
      defaultName: '铁犁大农场', oceanName: '深海轮作藻园',
      unlockTech: 'iron_plough', baseCost: { lumber: 56, stone: 46, iron: 4 }, costScale: 1.34,
      desc: '配备重型铁犁与轮作田网的帝国庄园，每座令农夫产出 +16% 并自产 +0.25 粮/s。',
      oceanDesc: '配备熟铁翻耙与多层轮作架的深海藻园，每座令藻农产出 +16% 并自产 +0.25 藻贝/s。',
      effectShort: '农夫 +16% · +0.25 粮/s', oceanShort: '藻农 +16% · +0.25 藻贝/s'
    },
    {
      id: 'iron_silo', phase: 1, zone: 'estate',
      defaultName: '铁箍粮仓', oceanName: '钢骨保鲜仓',
      unlockTech: 'iron_plough', baseCost: { stone: 68, lumber: 58, iron: 5 }, costScale: 1.32,
      desc: '铁带箍紧防潮防鼠的高大圆仓，大幅扩充粮木石库容并显著降低余粮腐败。',
      oceanDesc: '熟铁肋条加固的深海冷流保鲜圆仓，大幅扩充藻贝与建材库容并降低损耗。',
      effectShort: '粮限 +480 · 木/石 +240 · 抗腐', oceanShort: '藻贝 +480 · 深木/玄武 +240 · 保鲜'
    },
    {
      id: 'iron_mine', phase: 1, zone: 'steelworks',
      defaultName: '深井铁矿', oceanName: '裂谷铁矿井',
      unlockTech: 'bloomery_iron', baseCost: { lumber: 64, stone: 68, iron_ore: 20 }, costScale: 1.38,
      desc: '深入岩层的铁矿竖井与卷扬架，每座 +15% 铁矿工效率、自产铁矿 +0.55/s、铁/石上限 +180。',
      oceanDesc: '顺着海底裂谷布设的富铁采掘井，每座 +15% 采矿效率、自产铁砂 +0.55/s、铁砂/玄武上限 +180。',
      effectShort: '铁矿工 +15% · +0.55铁/s · 铁/石限+180', oceanShort: '铁矿员 +15% · +0.55砂/s · 砂/岩限+180'
    },
    {
      id: 'coal_mine', phase: 1, zone: 'steelworks',
      defaultName: '煤矿竖井', oceanName: '热泉硫碳井',
      unlockTech: 'coal_prospecting', baseCost: { lumber: 74, stone: 78, iron: 5 }, costScale: 1.38,
      desc: '深掘高热值煤层，每座 +15% 煤矿工效率、自产煤炭 +0.45/s、煤炭上限 +180。',
      oceanDesc: '沿黑烟囱沉积带开掘的高能硫碳井，每座 +15% 硫碳采掘效率、自产 +0.45/s、上限 +180。',
      effectShort: '煤矿工 +15% · +0.45煤/s · 煤限+180', oceanShort: '硫碳员 +15% · +0.45碳/s · 碳限+180'
    },
    {
      id: 'blast_furnace', phase: 2, zone: 'steelworks',
      defaultName: '双轴鼓风高炉', oceanName: '双轴热泉高炉',
      unlockTech: 'blast_furnace_tech', baseCost: { stone: 130, iron_ore: 65, iron: 10, coal: 35 }, costScale: 1.36,
      fireRelated: true,
      desc: '帝国重工业心脏！每座提供 +1 高炉分配槽（燃料轴与铁矿+10%增幅/精钢严格按料冶炼）、+2 炉工、+1 工匠，铁/煤上限 +140。',
      oceanDesc: '深海重工业心脏！每座提供 +1 高炉分配槽（供能轴与铁砂+10%富集/合金钢严格按料冶炼）、+2 炉师、+1 工匠，砂/碳上限 +140。',
      effectShort: '+1 双轴高炉槽 · +2炉工/+1工匠 · 铁煤限+140', oceanShort: '+1 双轴熔腔槽 · +2炉师/+1工匠 · 砂碳限+140'
    },
    {
      id: 'cement_mill', phase: 2, zone: 'steelworks',
      defaultName: '水泥磨坊', oceanName: '火山灰磨室',
      unlockTech: 'pozzolan_cement', baseCost: { stone: 120, lumber: 90, iron: 9, coal: 30 }, costScale: 1.38,
      fireRelated: true,
      desc: '研磨煅烧灰浆水泥的工业磨坊，每座 +2 水泥工岗位、水泥加工提速 +8%、石料上限 +180。',
      oceanDesc: '压合海底火山灰与玄武岩粉的深海磨室，每座 +2 灰浆工岗位、水泥加工提速 +8%、玄武上限 +180。',
      effectShort: '+2 水泥工 · 水泥提速 +8% · 石限+180', oceanShort: '+2 灰浆工 · 水泥提速 +8% · 岩限+180'
    },
    {
      id: 'glass_foundry', phase: 2, zone: 'steelworks',
      defaultName: '玻璃工坊', oceanName: '晶镜熔室',
      unlockTech: 'glass_blowing', baseCost: { stone: 140, cement: 10, coal: 48, iron: 10 }, costScale: 1.36,
      fireRelated: true,
      desc: '吹制高纯度光学玻璃的精炼工坊，每座 +2 工匠、+1 学者、玻璃提速 +12%、科学上限 +200。',
      oceanDesc: '以热泉超温熔铸深海耐压晶镜的工室，每座 +2 工匠、+1 学者、晶镜提速 +12%、博物上限 +200。',
      effectShort: '+2 工匠/+1 学者 · 玻璃提速+12% · 科限+200', oceanShort: '+2 工匠/+1 学者 · 晶镜提速+12% · 博限+200'
    },
    {
      id: 'grand_academy', phase: 3, zone: 'academy',
      defaultName: '帝国学院', oceanName: '深海博物总院',
      unlockTech: 'imperial_academy', baseCost: { stone: 210, cement: 14, steel: 12, glass: 6, gold: 240 }, costScale: 1.28,
      desc: '汇聚全帝国博学之士的高等书院，每座 +2 学者、+550 科学上限（印书坊每座再协同 +3%）与 +3% 科学产出。',
      oceanDesc: '汇聚深海博学之士的穹顶博物总院，每座 +2 学者、+550 博物上限（铭印厅每座再协同 +3%）与 +3% 产出。',
      effectShort: '+2 学者 · 科限 +550(印书协同) · 科学+3%', oceanShort: '+2 学者 · 博限 +550(铭印协同) · 博物+3%'
    },
    {
      id: 'observatory', phase: 3, zone: 'academy',
      defaultName: '光学观星台', oceanName: '晶镜观潮台',
      unlockTech: 'optical_lenses', baseCost: { stone: 220, cement: 14, steel: 16, glass: 12, gold: 280 }, costScale: 1.30,
      desc: '装备大型折射望远镜的穹顶星台！每座 +1 学者、科学 +3%；断电 +450 科限，接入学院动力后跃升至 +950 科限（大型星仪 +1200，每座额外耗 1 MW）！',
      oceanDesc: '装备耐压晶镜与声呐阵列的深海观潮台！每座 +1 学者、博物 +3%；断电 +450 博限，接入博物动力后跃升至 +950 博限（巨型潮汐仪 +1200，每座额外耗 1 MW）！',
      effectShort: '+1 学者 · 断电+450/通电+950科限(耗+1MW)', oceanShort: '+1 学者 · 断电+450/通电+950博限(耗+1MW)'
    },
    {
      id: 'imperial_mint', phase: 1, zone: 'capital',
      defaultName: '帝国铸币厂', oceanName: '深海铭币署',
      unlockTech: 'mint_reform', baseCost: { stone: 110, lumber: 82, iron: 8, gold: 80 }, costScale: 1.36,
      desc: '压铸防伪帝国标准银金币并归档税册的官署，每座 +2 财官、+1 学者、国库上限 +750、税收 +6%、科学上限 +220。',
      oceanDesc: '冲压防伪深海合金铭币并归档税册的官署，每座 +2 财官、+1 学者、铭币上限 +750、税收 +6%、博物上限 +220。',
      effectShort: '+2 财官/+1 学者 · 国库 +750 · 科限+220', oceanShort: '+2 财官/+1 学者 · 铭币 +750 · 博限+220'
    },
    {
      id: 'grand_port', phase: 2, zone: 'citadel',
      defaultName: '帝国大港', oceanName: '洋流总港',
      unlockTech: 'grand_harbor_tech', baseCost: { lumber: 175, cement: 12, iron: 14, gold: 180 }, costScale: 1.36,
      desc: '巨舰云集的深水帝国港埠，开启 4:1 集市买卖，每座 +3 条被动商路、+1 财官、+1 军团、国库 +420、全基础库容 +180、科限 +220。',
      oceanDesc: '连通四大洋流的深海货运总港，开启 4:1 广场买卖，每座 +3 条被动商路、+1 财官、+1 卫团、铭币 +420、全库容 +180、博限 +220。',
      effectShort: '集市 · +3 商路 · 国库+420 · 全限+180/科限+220', oceanShort: '广场 · +3 商路 · 铭币+420 · 全限+180/博限+220'
    },
    {
      id: 'iron_fortress', phase: 1, zone: 'citadel',
      defaultName: '铁壁要塞', oceanName: '深海钢堡',
      unlockTech: 'iron_infantry', baseCost: { stone: 135, lumber: 95, iron: 10, gold: 90 }, costScale: 1.46,
      desc: '铁包城门与重石棱堡构筑的边境要塞，每座 +3 铁甲军团岗位、军力 +18%、外敌袭扰损失 -18%。',
      oceanDesc: '淬铁护板与玄武厚壁构筑的深海钢堡，每座 +3 钢甲卫团岗位、军力 +18%、海渊袭扰损失 -18%。',
      effectShort: '+3 军团 · 军力 +18% · 减损 18%', oceanShort: '+3 卫团 · 军力 +18% · 减损 18%'
    },
    {
      id: 'field_hospital', phase: 3, zone: 'citadel',
      defaultName: '战地医馆', oceanName: '深海疗愈舱',
      unlockTech: 'field_medicine', baseCost: { cement: 14, iron: 14, glass: 8, gold: 240 }, costScale: 1.40,
      desc: '配齐铁质手术器械与洁净病房的帝国医馆，每座 +1 军团、士气 +4%/上限 +2%、人口增长 +8%、袭扰损失 -18%。',
      oceanDesc: '配齐耐蚀器械与温控疗愈池的深海医舱，每座 +1 卫团、士气 +4%/上限 +2%、人口增长 +8%、袭扰损失 -18%。',
      effectShort: '+1 军团 · 士气+4%/限+2% · 增长+8%', oceanShort: '+1 卫团 · 士气+4%/限+2% · 增长+8%'
    },
    {
      id: 'printing_hall', phase: 3, zone: 'academy',
      defaultName: '帝国印书坊', oceanName: '声纹铭印厅',
      unlockTech: 'academic_journals', baseCost: { lumber: 195, cement: 12, steel: 14, iron: 16, gold: 260 }, costScale: 1.28,
      desc: '批量刊印科学期刊与工程图谱，每座 +1 工匠、科学上限 +180、科学产出 +5%、学院上限协同 +3%、科技省知 -2.5%（上限 -15%）！',
      oceanDesc: '批量复制声波晶板与工程图谱，每座 +1 工匠、博物上限 +180、博物产出 +5%、总院上限协同 +3%、科技省博 -2.5%（上限 -15%）！',
      effectShort: '+1工匠 · 科限+180 · 科学+5% · 学院+3% · 省知限-15%', oceanShort: '+1工匠 · 博限+180 · 博物+5% · 总院+3% · 省博限-15%'
    },
    {
      id: 'steam_boiler', phase: 4, zone: 'steelworks',
      defaultName: '实验蒸汽锅炉', oceanName: '热泉压气动力机',
      unlockTech: 'high_pressure_boiler', baseCost: { steel: 780, cement: 240, glass: 115, iron: 160, coal: 1200, gold: 6800 }, costScale: 1.48,
      fireRelated: true,
      desc: '以高压蒸汽驱动巨型飞轮！每座提供 +5 MW 强力机械动力（耗 0.40 煤炭/s）、+2 炉工、工业成品 +5%，也是点亮满载观星网格与蒸汽黎明的必备工程！',
      oceanDesc: '引超临界热泉驱动深海压气涡轮！每座提供 +5 MW 强力潮汐动力（耗 0.40 硫碳/s）、+2 炉师、工业成品 +5%，也是点亮满载观潮网格与动力黎明的必备工程！',
      effectShort: '+5 MW 强动力(0.4煤/s) · +2炉工 · 收官必备', oceanShort: '+5 MW 强动力(0.4碳/s) · +2炉师 · 收官必备'
    }
  ];

  // =========================================================================
  // 5. 四幕 38 项科技树（8 + 10 + 10 + 10 = 38，100% 匹配设计文档 §2.5）
  // =========================================================================
  const ACT_META = {
    land: [
      { tier: 1, title: '第一幕 · 黑铁初锻', subtitle: '块炼熟铁、探煤开井、水车动力网格与铸币铁军' },
      { tier: 2, title: '第二幕 · 高炉与水泥', subtitle: '双轴鼓风高炉、渗碳炼钢、钢筋水泥、帝制与大港' },
      { tier: 3, title: '第三幕 · 精钢与学院', subtitle: '坩埚转炉精钢、学院三方交叉科研、重甲与大陆联邦' },
      { tier: 4, title: '第四幕 · 钢铁巨构与蒸汽黎明', subtitle: '四阶钢铁奇观、热风高炉、高压蒸汽锅炉与机械新时代' }
    ],
    ocean: [
      { tier: 1, title: '第一幕 · 深海黑铁初淬', subtitle: '裂谷淬铁、热泉硫碳、潮汐轮机网格与铭币钢卫' },
      { tier: 2, title: '第二幕 · 热泉高炉与火山灰', subtitle: '双轴热泉高炉、深海合金钢、钢骨水泥、海国帝制与总港' },
      { tier: 3, title: '第三幕 · 合金钢与博物院', subtitle: '精炼合金钢、博物院三方交叉科研、重钢卫与诸省联邦' },
      { tier: 4, title: '第四幕 · 钢骨穹顶与动力黎明', subtitle: '四阶深海穹顶、超温热泉高炉、高压压气机与动力新时代' }
    ]
  };

  const TECHS = [
    // ----- 第一幕 · 黑铁初锻（8 项） -----
    {
      id: 'bloomery_iron', tier: 1, name: '块炼熟铁',
      prereqs: [], cost: { iron_ore: 42, lumber: 52, stone: 48 },
      fireRelated: true,
      desc: '在竖炉中将铁矿直接还原并反复锻打除渣，正式量产坚硬耐用的熟铁锭！',
      effectTag: '解锁「熟铁锭」、深井铁矿与铁镜工匠（2 基础席）· 铁矿工 +12%',
      goalHint: '攒足铁矿与原木研究「块炼熟铁」',
      ocean: {
        name: '裂谷淬铁',
        desc: '在封闭热泉裂隙腔内将裂谷铁砂高温还原并压锻除渣，量产耐蚀淬海熟铁！',
        effectTag: '解锁「淬海熟铁」、裂谷铁矿井与铁晶工匠（2 基础席）· 铁矿员 +12%',
        goalHint: '攒足裂谷铁砂与巨藻深木研究「裂谷淬铁」'
      }
    },
    {
      id: 'iron_plough', tier: 1, name: '重型铁犁',
      prereqs: ['bloomery_iron'], cost: { food: 130, lumber: 110, iron: 6, knowledge: 90 },
      desc: '铸造宽厚熟铁犁铧深翻硬土，开辟水车庄园区并兴建铁犁大农场与铁箍粮仓。',
      effectTag: '开辟水车庄园 · 解锁铁犁大农场与铁箍粮仓 · 农夫 +20%',
      goalHint: '研究「重型铁犁」开辟庄园稳固粮产',
      ocean: {
        name: '熟铁翻耙',
        desc: '压锻耐蚀熟铁深耕耙具翻新富矿海谷，开辟潮汐藻园区并兴建轮作藻园与保鲜仓。',
        effectTag: '开辟潮汐藻园 · 解锁深海轮作藻园与钢骨保鲜仓 · 藻农 +20%',
        goalHint: '研究「熟铁翻耙」开辟潮汐藻园稳固粮产'
      }
    },
    {
      id: 'coal_prospecting', tier: 1, name: '煤炭勘探',
      prereqs: ['bloomery_iron'], cost: { stone: 120, iron_ore: 95, iron: 7, knowledge: 105 },
      desc: '沿着黑色岩脉探明高热值煤炭储层，解锁煤炭开采、煤矿竖井与煤矿工岗位。',
      effectTag: '解锁「煤炭」、煤矿竖井与煤矿工岗位',
      goalHint: '研究「煤炭勘探」获取高能燃料煤炭',
      ocean: {
        name: '硫碳勘探',
        desc: '沿着黑烟囱裂隙群探明高能硫碳沉积带，解锁热泉硫碳开采、硫碳井与采矿员。',
        effectTag: '解锁「热泉硫碳」、热泉硫碳井与硫碳采矿员岗位',
        goalHint: '研究「硫碳勘探」获取深海高能燃料硫碳'
      }
    },
    {
      id: 'wrought_forging', tier: 1, name: '熟铁锻造',
      prereqs: ['bloomery_iron'], cost: { iron_ore: 110, lumber: 120, iron: 9, knowledge: 115 },
      desc: '推广铁砧重锤与标准锻模，稳步提高熟铁成材率与采矿伐木工具锋利度。',
      effectTag: '熟铁成品 +12% · 原木 +18% · 亲手采掘 +25%',
      goalHint: '研究「熟铁锻造」加速熟铁与基础原料供给',
      ocean: {
        name: '深海锻压艺',
        desc: '推广承压铁砧与标准压模，稳步提高淬海熟铁成品率与采掘器具耐蚀度。',
        effectTag: '淬海熟铁 +12% · 巨藻深木 +18% · 亲手采掘 +25%',
        goalHint: '研究「深海锻压艺」加速熟铁与深海原料供给'
      }
    },
    {
      id: 'waterwheel_drive', tier: 1, name: '水车机械传动',
      prereqs: ['iron_plough', 'wrought_forging'], cost: { lumber: 190, stone: 170, iron: 14, knowledge: 250 },
      desc: '将奔流河水转化为旋转机械轴力！建造水车磨坊并开启四大模块「机械动力网格」！',
      effectTag: '解锁水车磨坊（磨粮 ↔ +2 MW 动力切换）与机械动力网格',
      goalHint: '研究「水车机械传动」建立帝国机械动力网格',
      ocean: {
        name: '潮汐轮机驱动',
        desc: '利用强洋流推动海底涡轮轴组！建造潮汐轮机站并开启四大模块「潮汐动力网格」！',
        effectTag: '解锁潮汐轮机站（加工 ↔ +2 MW 动力切换）与潮汐动力网格',
        goalHint: '研究「潮汐轮机驱动」建立深海机械动力网格'
      }
    },
    {
      id: 'imperial_roads', tier: 1, name: '帝国驰道',
      prereqs: ['iron_plough'], cost: { stone: 165, lumber: 145, iron: 10, knowledge: 125 },
      desc: '修筑石板干道串联各地驿站与文书馆，扩大全帝国仓储上限、科学上限并增设学者席位。',
      effectTag: '科学上限 +220 & +5% · +1 学者席 · 全基础库容 +10% · 全局 +3%',
      goalHint: '研究「帝国驰道」扩充库容与科学上限',
      ocean: {
        name: '深海洋流干道',
        desc: '沿主洋流标定声呐航道与中继驿站，扩大全海国储窖上限、博物上限并增设学者席位。',
        effectTag: '博物上限 +220 & +5% · +1 学者席 · 全基础库容 +10% · 全局 +3%',
        goalHint: '研究「深海洋流干道」扩充库容与博物上限'
      }
    },
    {
      id: 'iron_infantry', tier: 1, name: '铁甲步兵',
      prereqs: ['wrought_forging'], cost: { food: 210, iron_ore: 130, iron: 15, knowledge: 300 },
      desc: '为常备军配齐熟铁长矛与环甲，开辟铁壁要塞并正式经略周边三大行省！',
      effectTag: '开辟铁壁要塞 · 解锁铁壁要塞、铁甲军团与周边三行省',
      goalHint: '研究「铁甲步兵」开辟要塞并开启三行省经略',
      ocean: {
        name: '钢甲卫队',
        desc: '为深海常备军配齐熟铁重戟与耐压护甲，开辟深海钢堡并正式经略周边三大海省！',
        effectTag: '开辟深海钢堡 · 解锁深海钢堡、钢甲卫团与周边三海省',
        goalHint: '研究「钢甲卫队」开辟钢堡并开启三海省经略'
      }
    },
    {
      id: 'mint_reform', tier: 1, name: '帝国币制改革',
      prereqs: ['imperial_roads'], cost: { stone: 200, iron: 14, gold: 180, knowledge: 335 },
      desc: '统一全境币重成色并设立帝国铸币厂，开启 0%–45% 帝国税率调节滑块！',
      effectTag: '解锁帝国铸币厂（+220 科限/+1 学者）、帝国财官与税率调节滑块（0%–45%）',
      goalHint: '研究「帝国币制改革」开启帝国税收与铸币厂',
      ocean: {
        name: '深海铭币改革',
        desc: '统一全海域合金铭币标准并设立铭币署，开启 0%–45% 海国税率调节滑块！',
        effectTag: '解锁深海铭币署（+220 博限/+1 学者）、铭币财官与税率调节滑块（0%–45%）',
        goalHint: '研究「深海铭币改革」开启海国税收与铭币署'
      }
    },

    // ----- 第二幕 · 高炉与水泥（10 项） -----
    {
      id: 'blast_furnace_tech', tier: 2, name: '双轴鼓风高炉',
      prereqs: ['coal_prospecting', 'wrought_forging'], cost: { stone: 420, iron_ore: 280, coal: 190, iron: 26, gold: 420, knowledge: 520 },
      fireRelated: true,
      desc: '建造高耸竖式鼓风炉，开启「双轴高炉分配器」——自由选配原木/煤炭燃料并增幅铁矿产量！',
      effectTag: '解锁双轴鼓风高炉、高炉炉工与高炉燃料/铁矿增幅分配器（+10%/炉）',
      goalHint: '研究「双轴鼓风高炉」迈入高温工业冶金',
      ocean: {
        name: '双轴热泉高炉',
        desc: '架设双腔导流超温热泉炉，开启「双轴高炉分配器」——自由选配巨藻/硫碳供能并增幅铁砂！',
        effectTag: '解锁双轴热泉高炉、热泉炉师与高炉供能/铁砂富集分配器（+10%/炉）',
        goalHint: '研究「双轴热泉高炉」迈入深海高温冶金'
      }
    },
    {
      id: 'steel_carburizing', tier: 2, name: '渗碳炼钢术',
      prereqs: ['blast_furnace_tech'], cost: { iron_ore: 420, coal: 320, iron: 45, gold: 780, knowledge: 980 },
      fireRelated: true,
      desc: '在鼓风高炉中精确控碳还原铁水，解锁「精钢锭」与高炉「精钢冶炼模式」（2.0铁+0.35煤+燃料→1钢/s）！',
      effectTag: '解锁「精钢锭」与高炉精钢冶炼模式（严格按料守恒）',
      goalHint: '研究「渗碳炼钢术」开启高炉精钢冶炼',
      ocean: {
        name: '深海渗碳合金钢',
        desc: '在超压热泉高炉内精确控碳压炼铁砂，解锁「深海合金钢」与高炉「合金钢冶炼模式」（2.0砂+0.35碳+供能→1钢/s）！',
        effectTag: '解锁「深海合金钢」与高炉合金钢冶炼模式（严格按料守恒）',
        goalHint: '研究「深海渗碳合金钢」开启高炉合金钢冶炼'
      }
    },
    {
      id: 'pozzolan_cement', tier: 2, name: '火山灰水泥',
      prereqs: ['coal_prospecting', 'imperial_roads'], cost: { stone: 480, coal: 220, iron: 30, gold: 480, knowledge: 620 },
      fireRelated: true,
      desc: '将石灰石与火山灰研烧调配出坚若磐石的凝硬水泥，大幅革新帝国建筑工程！',
      effectTag: '解锁「灰浆水泥」、水泥磨坊与水泥工岗位',
      goalHint: '研究「火山灰水泥」解锁工业建材水泥',
      ocean: {
        name: '深海火山灰水泥',
        desc: '将海底火山灰与玄武岩粉压合为水下速凝水泥，革新深海耐压巨构建筑工程！',
        effectTag: '解锁「火山灰水泥」、火山灰磨室与灰浆工岗位',
        goalHint: '研究「深海火山灰水泥」解锁水下速凝水泥'
      }
    },
    {
      id: 'iron_rebar', tier: 2, name: '熟铁钢筋骨架',
      prereqs: ['pozzolan_cement', 'wrought_forging'], cost: { stone: 620, cement: 36, iron: 48, gold: 880, knowledge: 1150 },
      desc: '在浇筑水泥内嵌熟铁钢筋，解锁高密「帝国公寓」并使全局建筑水泥造价永久 -10%！',
      effectTag: '解锁帝国公寓（+9 人口）· 全局水泥花费 -10% · 全库容 +10%',
      goalHint: '研究「熟铁钢筋骨架」解锁帝国公寓并省 10% 水泥',
      ocean: {
        name: '深海钢骨筋网',
        desc: '在火山灰水泥中编织耐蚀熟铁筋网，解锁「多层钢骨礁厦」并使全局水泥造价永久 -10%！',
        effectTag: '解锁多层钢骨礁厦（+9 人口）· 全局水泥花费 -10% · 全库容 +10%',
        goalHint: '研究「深海钢骨筋网」解锁钢骨礁厦并省 10% 水泥'
      }
    },
    {
      id: 'mechanical_gears', tier: 2, name: '精密齿轮传动',
      prereqs: ['waterwheel_drive', 'wrought_forging'], cost: { lumber: 540, iron: 42, coal: 260, gold: 640, knowledge: 820 },
      desc: '用熟铁铸造标准渐开线齿轮箱，提升水车磨坊粮效与全机械动力网格的增幅效率！',
      effectTag: '水车磨粮 +25% · 机械动力网格全模块增幅 ×1.15 · 熟铁/水泥成品 +8%',
      goalHint: '研究「精密齿轮传动」强化机械动力网格',
      ocean: {
        name: '耐压齿轮传动',
        desc: '用耐蚀熟铁铸造深海密封齿轮箱，提升潮汐轮机产效与潮汐动力网格增幅！',
        effectTag: '轮机加工 +25% · 潮汐动力网格全模块增幅 ×1.15 · 熟铁/水泥成品 +8%',
        goalHint: '研究「耐压齿轮传动」强化潮汐动力网格'
      }
    },
    {
      id: 'lumber_sawmill', tier: 2, name: '水力锯木厂',
      prereqs: ['waterwheel_drive'], cost: { lumber: 480, stone: 380, iron: 32, gold: 520, knowledge: 680 },
      desc: '借旋转轴力驱动往复锯排高效成材，原木产量提升且高炉原木供能消耗降低 20%！',
      effectTag: '原木产出 +30% · 原木上限 +20% · 高炉原木燃料消耗 -20%',
      goalHint: '研究「水力锯木厂」化解早期原木消耗压力',
      ocean: {
        name: '潮汐切藻机',
        desc: '借潮汐涡轮驱动高速切藻刃组，巨藻深木产量提升且高炉深木配材消耗降低 20%！',
        effectTag: '巨藻深木 +30% · 深木上限 +20% · 高炉深木供能消耗 -20%',
        goalHint: '研究「潮汐切藻机」化解早期巨藻深木压力'
      }
    },
    {
      id: 'grand_harbor_tech', tier: 2, name: '帝国大港航运',
      prereqs: ['mint_reform', 'iron_infantry'], cost: { lumber: 640, cement: 42, iron: 50, gold: 1150, knowledge: 1250 },
      desc: '兴建可停泊铁箍巨舰的深水帝国大港，开启 4:1 集市买卖与每座 +3 条被动进出口商路！',
      effectTag: '解锁帝国大港（4:1 买卖 + 3 条被动商路 + 220 科限）· 商路运量 +18%',
      goalHint: '研究「帝国大港航运」开启集市与被动商路',
      ocean: {
        name: '深海洋流总港',
        desc: '沿深海主干流修筑钢骨系泊总港，开启 4:1 广场买卖与每座 +3 条深海被动商路！',
        effectTag: '解锁洋流总港（4:1 广场 + 3 条被动商路 + 220 博限）· 商路运量 +18%',
        goalHint: '研究「深海洋流总港」开启广场与洋流商路'
      }
    },
    {
      id: 'provincial_governor', tier: 2, name: '行省总督制',
      prereqs: ['mint_reform', 'iron_infantry'], cost: { cement: 50, iron: 54, gold: 1450, knowledge: 1550 },
      desc: '建立直属中央的行省总督与官僚署，终结高人口联盟混乱，并解锁外交归附与财政并购行省！',
      effectTag: '解锁帝国君主/匠师公会政体 · 解锁行省归附/并购 · 科学限 +320 & +5% · +2 学者席',
      goalHint: '研究「行省总督制」确立帝制并开启三路径整合行省',
      ocean: {
        name: '海省总督制',
        desc: '建立直属帝都的海省总督署，终结高人口松散同盟混乱，并解锁外交归附与财政并购海省！',
        effectTag: '解锁深海帝制/工匠商盟政体 · 解锁海省归附/并购 · 博物限 +320 & +5% · +2 学者席',
        goalHint: '研究「海省总督制」确立政体并开启三路径整合海省'
      }
    },
    {
      id: 'civic_republic', tier: 2, name: '共和议会宪章',
      prereqs: ['provincial_governor'], cost: { cement: 64, steel: 95, gold: 2100, knowledge: 2250 },
      desc: '制定制衡有序的帝国共和宪章，解锁「共和议会」政体并抬升全境士气上限与学术空间。',
      effectTag: '解锁「共和议会」政体 · 士气上限 +4% · 高税不满 -15% · 科学限 +400',
      goalHint: '研究「共和议会宪章」解锁共和政体与高士气上限',
      ocean: {
        name: '深海共和宪章',
        desc: '镌刻深海诸礁代表议事宪章，解锁「深海共和议会」政体并抬升全海国士气与博物容量。',
        effectTag: '解锁「深海共和议会」政体 · 士气上限 +4% · 高税不满 -15% · 博物限 +400',
        goalHint: '研究「深海共和宪章」解锁深海共和政体'
      }
    },
    {
      id: 'glass_blowing', tier: 2, name: '光学玻璃吹制',
      prereqs: ['blast_furnace_tech', 'pozzolan_cement'], cost: { stone: 780, coal: 420, cement: 56, gold: 1650, knowledge: 1850 },
      fireRelated: true,
      desc: '掌握高纯石英熔炼与吹管成型技艺，解锁「光学玻璃」与玻璃工坊，为光学仪器铺路！',
      effectTag: '解锁「光学玻璃」与玻璃工坊（+1 学者 · +200 科限）· 学院科学 +10%',
      goalHint: '研究「光学玻璃吹制」制备观星与奇观所需的玻璃',
      ocean: {
        name: '热泉晶镜熔铸',
        desc: '利用热泉超温腔熔铸高纯耐压矽晶镜片，解锁「热泉晶镜」与晶镜熔室，为深海光学铺路！',
        effectTag: '解锁「热泉晶镜」与晶镜熔室（+1 学者 · +200 博限）· 深海博物学 +10%',
        goalHint: '研究「热泉晶镜熔铸」制备观潮与穹顶所需的晶镜'
      }
    },

    // ----- 第三幕 · 精钢与学院（10 项） -----
    {
      id: 'crucible_steel', tier: 3, name: '坩埚精钢',
      prereqs: ['steel_carburizing', 'glass_blowing'], cost: { iron_ore: 880, coal: 560, steel: 190, glass: 48, gold: 2600, knowledge: 3800 },
      fireRelated: true,
      desc: '以密闭耐热坩埚均匀熔炼纯钢，杂质尽除，高炉精钢与熟铁成材效率稳步提升！',
      effectTag: '精钢冶炼成品 +12% · 熟铁成品 +10%',
      goalHint: '研究「坩埚精钢」提升高炉精钢成材率',
      ocean: {
        name: '密闭腔合金钢',
        desc: '在承压密闭热泉坩埚内均匀熔炼高纯合金钢，高炉合金钢与熟铁成材效率稳步提升！',
        effectTag: '合金钢冶炼成品 +12% · 淬海熟铁成品 +10%',
        goalHint: '研究「密闭腔合金钢」提升高炉合金钢成材率'
      }
    },
    {
      id: 'bessemer_proto', tier: 3, name: '底吹转炉雏形',
      prereqs: ['crucible_steel', 'mechanical_gears'], cost: { iron_ore: 1150, coal: 780, steel: 380, cement: 120, gold: 4300, knowledge: 7800 },
      fireRelated: true,
      desc: '向炽热铁水底吹强气流快速脱碳成钢，高炉煤耗降低、精钢收率再上一层楼！',
      effectTag: '精钢冶炼成品 +15% · 高炉煤耗 -15%',
      goalHint: '研究「底吹转炉雏形」突破精钢量产瓶颈',
      ocean: {
        name: '超压喷流精炼',
        desc: '向炽热铁砂液底喷超临界流体快速精炼成钢，高炉硫碳消耗降低、合金钢收率跃升！',
        effectTag: '合金钢冶炼成品 +15% · 高炉硫碳耗 -15%',
        goalHint: '研究「超压喷流精炼」突破合金钢量产瓶颈'
      }
    },
    {
      id: 'imperial_academy', tier: 3, name: '帝国大书院',
      prereqs: ['civic_republic', 'glass_blowing'], cost: { stone: 920, cement: 75, steel: 145, glass: 44, gold: 2400, knowledge: 3100 },
      desc: '在星丘高岗兴建宏伟的帝国学院，开辟帝国学院区并正式构筑学院科学上限壁垒！',
      effectTag: '开辟帝国学院区 · 解锁帝国学院（+2 学者 · +550 科学上限）',
      goalHint: '研究「帝国大书院」开辟学院区并突破科学上限',
      ocean: {
        name: '深海博物总院',
        desc: '在澄澈孤山兴建宏伟的深海博物总院，开辟深海博物院区并正式构筑深海博物上限体系！',
        effectTag: '开辟深海博物院区 · 解锁深海博物总院（+2 学者 · +550 博物上限）',
        goalHint: '研究「深海博物总院」开辟博物院区并突破上限'
      }
    },
    {
      id: 'optical_lenses', tier: 3, name: '精密光学镜片',
      prereqs: ['imperial_academy', 'glass_blowing'], cost: { cement: 90, steel: 230, glass: 68, gold: 3000, knowledge: 4500 },
      desc: '精磨凹凸复合透镜打造天文望远镜，建造「光学观星台」（接入学院动力后上限翻倍跃升）！',
      effectTag: '解锁光学观星台（断电 +450 / 通电 +950 科限 · 耗+1MW）· 玻璃成品 +12%',
      goalHint: '研究「精密光学镜片」建造通电观星台突破科限',
      ocean: {
        name: '深海复眼晶镜',
        desc: '精磨多层耐压复合晶镜打造深海观潮仪，建造「晶镜观潮台」（接入博物动力后上限跃升）！',
        effectTag: '解锁晶镜观潮台（断电 +450 / 通电 +950 博限 · 耗+1MW）· 晶镜成品 +12%',
        goalHint: '研究「深海复眼晶镜」建造通电观潮台突破博限'
      }
    },
    {
      id: 'academic_journals', tier: 3, name: '学院刊物与印书',
      prereqs: ['imperial_academy'], cost: { lumber: 1100, steel: 270, iron: 105, gold: 3400, knowledge: 5600 },
      desc: '兴建帝国印书坊定期刊印格物论文与工程图谱，全面协同学院上限、科研速率并微降科技知识开销！',
      effectTag: '解锁帝国印书坊（+180 科限 · 科学+5% · 学院上限+3%/坊 · 省知上限-15%）',
      goalHint: '研究「学院刊物与印书」建造印书坊协同学院科研',
      ocean: {
        name: '深海铭印期刊',
        desc: '兴建声纹铭印厅定期复制格物晶板与工程图谱，全面协同总院上限、博物速率并微降科技开销！',
        effectTag: '解锁声纹铭印厅（+180 博限 · 博物+5% · 总院上限+3%/厅 · 省博上限-15%）',
        goalHint: '研究「深海铭印期刊」建造铭印厅协同博物科研'
      }
    },
    {
      id: 'crane_hoists', tier: 3, name: '齿轮起重机',
      prereqs: ['mechanical_gears', 'iron_rebar'], cost: { lumber: 1250, cement: 115, steel: 330, iron: 115, gold: 3900, knowledge: 6800 },
      desc: '以滑轮组与棘轮齿轮吊装万吨巨石与钢梁，使全帝国建筑涨价指数 -0.01 并扩容仓库！',
      effectTag: '全建筑涨价指数 -0.01 · 水泥成品 +12% · 全基础库容 +12%',
      goalHint: '研究「齿轮起重机」减缓建筑涨价并扩容仓库',
      ocean: {
        name: '浮力齿轮吊臂',
        desc: '结合浮力囊与棘轮齿轮吊装深海巨岩与钢骨，使全海国建筑涨价指数 -0.01 并扩容储窖！',
        effectTag: '全建筑涨价指数 -0.01 · 火山灰水泥成品 +12% · 全基础库容 +12%',
        goalHint: '研究「浮力齿轮吊臂」减缓建筑涨价并扩容储窖'
      }
    },
    {
      id: 'heavy_cataphracts', tier: 3, name: '重装精钢铁骑',
      prereqs: ['steel_carburizing', 'iron_infantry'], cost: { food: 1500, steel: 420, iron: 135, gold: 4600, knowledge: 8600 },
      desc: '以全身精钢板甲武装王牌冲锋军团，军力暴涨且行省围城占领所需常备驻军 -1！',
      effectTag: '全军战力 +45% · 突袭战利品 +25% · 行省占领驻军需求 -1',
      goalHint: '研究「重装精钢铁骑」横扫边防并轻松占领行省',
      ocean: {
        name: '深海重钢卫团',
        desc: '以全覆式合金钢耐压重甲与喷流长戟武装精锐卫团，军力暴涨且海省占领所需驻军 -1！',
        effectTag: '全军战力 +45% · 突袭战利品 +25% · 海省占领驻军需求 -1',
        goalHint: '研究「深海重钢卫团」横扫外海并轻松占领海省'
      }
    },
    {
      id: 'field_medicine', tier: 3, name: '帝国战地医术',
      prereqs: ['iron_infantry', 'imperial_academy'], cost: { cement: 135, glass: 95, iron: 140, gold: 4900, knowledge: 9600 },
      desc: '系统推行清创缝合与军医署制度，解锁战地医馆，稳步提升人口增长与士气上限！',
      effectTag: '解锁战地医馆 · 人口增长 +15% · 出征厌战减半',
      goalHint: '研究「帝国战地医术」建造战地医馆拉升士气与增长',
      ocean: {
        name: '深海疗愈医学',
        desc: '系统推行温控疗愈池与耐蚀外科器械，解锁深海疗愈舱，稳步提升人口增长与士气上限！',
        effectTag: '解锁深海疗愈舱 · 人口增长 +15% · 出征厌战减半',
        goalHint: '研究「深海疗愈医学」建造疗愈舱拉升士气与增长'
      }
    },
    {
      id: 'black_powder_mining', tier: 3, name: '黑火药爆破采矿',
      prereqs: ['coal_prospecting', 'crucible_steel'], cost: { coal: 980, stone: 1550, steel: 480, gold: 5400, knowledge: 10800 },
      fireRelated: true,
      desc: '将硝石硫磺木炭配制成开山炸药用于深井爆破，铁矿、煤炭与石料开采效率跃升！',
      effectTag: '铁矿、煤炭与石料开采产出 +20%',
      goalHint: '研究「黑火药爆破采矿」增强深井矿产供给',
      ocean: {
        name: '热压裂岩采矿',
        desc: '将超压热泉水柱注入裂谷岩缝瞬时爆裂矿层，铁砂、硫碳与玄武岩采掘效率跃升！',
        effectTag: '裂谷铁砂、热泉硫碳与玄武岩采掘产出 +20%',
        goalHint: '研究「热压裂岩采矿」增强深海矿产供给'
      }
    },
    {
      id: 'continental_federation', tier: 3, name: '大陆联邦宪约',
      prereqs: ['civic_republic', 'grand_harbor_tech', 'heavy_cataphracts'], cost: { steel: 560, cement: 165, glass: 120, gold: 6200, knowledge: 12200 },
      desc: '确立平等自治的多行省联邦宪约！解锁「大陆联邦」政体，放大行省与帝国大一统红利！',
      effectTag: '解锁「大陆联邦」政体（每省 +4% · 一统红利升至 +24%）· 全局 +4%',
      goalHint: '研究「大陆联邦宪约」筹备帝国大一统',
      ocean: {
        name: '深海诸省联邦约',
        desc: '确立平等自治的深海诸省联邦宪约！解锁「深海诸省联邦」政体，放大海省与大一统红利！',
        effectTag: '解锁「深海诸省联邦」政体（每海省 +4% · 一统红利升至 +24%）· 全局 +4%',
        goalHint: '研究「深海诸省联邦约」筹备深海帝国大一统'
      }
    },

    // ----- 第四幕 · 钢铁巨构与蒸汽黎明（10 项） -----
    {
      id: 'lighthouse_blueprint', tier: 4, name: '星仪灯塔蓝图',
      prereqs: ['imperial_academy', 'optical_lenses', 'crane_hoists'], cost: { stone: 2100, cement: 185, steel: 680, glass: 140, gold: 7200, knowledge: 14500 },
      desc: '汇聚帝国学者、建筑师与光学匠师绘就巨构蓝图，正式启动四阶铁器奇观「星仪大图书馆与钢铁灯塔」！',
      effectTag: '开启四阶奇观「星仪大图书馆与钢铁灯塔」分段施工',
      goalHint: '研究「星仪灯塔蓝图」启动四阶铁器奇观',
      ocean: {
        name: '钢骨穹顶蓝图',
        desc: '汇聚深海博物学者与工程师绘就深海巨构蓝图，正式启动四阶奇观「裂谷钢骨观测穹顶」！',
        effectTag: '开启四阶奇观「裂谷钢骨观测穹顶」分段施工',
        goalHint: '研究「钢骨穹顶蓝图」启动四阶深海铁器奇观'
      }
    },
    {
      id: 'movable_type', tier: 4, name: '精钢活字印刷',
      prereqs: ['academic_journals', 'crucible_steel'], cost: { lumber: 1950, steel: 780, iron: 195, gold: 8200, knowledge: 16500 },
      desc: '以精钢铸造耐用活字模版，抬升帝国印书坊的科限贡献并略微节省后期科技费用！',
      effectTag: '印书坊科限升至 +240/座 · 科学上限 +8% · 全科技费用 -5%',
      goalHint: '研究「精钢活字印刷」全面提速后期科研',
      ocean: {
        name: '合金声纹活模',
        desc: '以合金钢铸造精密声纹活模，抬升铭印厅的博限贡献并略微节省后期科技费用！',
        effectTag: '铭印厅博限升至 +240/座 · 博物上限 +8% · 全科技费用 -5%',
        goalHint: '研究「合金声纹活模」全面提速后期博物科研'
      }
    },
    {
      id: 'grand_astrolabe', tier: 4, name: '大型精钢星仪',
      prereqs: ['optical_lenses', 'lighthouse_blueprint'], cost: { steel: 920, glass: 140, cement: 215, gold: 9400, knowledge: 19000 },
      desc: '用精钢齿轮与光学镜组筑成巨型赤道星仪，通电观星台的科限贡献跃升至 +1,200/座！',
      effectTag: '通电观星台科限升至 +1,200/座 · 科学产出 +12%',
      goalHint: '研究「大型精钢星仪」推高后期科学上限',
      ocean: {
        name: '深海巨型潮汐仪',
        desc: '用合金钢齿轮与晶镜阵列筑成巨型深海潮汐仪，通电观潮台的博限贡献跃升至 +1,200/座！',
        effectTag: '通电观潮台博限升至 +1,200/座 · 博物产出 +12%',
        goalHint: '研究「深海巨型潮汐仪」推高后期博物上限'
      }
    },
    {
      id: 'mine_drainage_pump', tier: 4, name: '深井机械抽水泵',
      prereqs: ['black_powder_mining', 'mechanical_gears'], cost: { iron: 230, steel: 1050, coal: 1550, gold: 10400, knowledge: 21500 },
      desc: '以齿轮连杆泵排干百丈深井积水，释放极深层富铁富煤储层并增强矿井机械传动！',
      effectTag: '铁矿与煤炭产出 +20% · 矿井动力增幅升至 +24% · 矿煤上限 +20%',
      goalHint: '研究「深井机械抽水泵」开启深层铁煤富矿',
      ocean: {
        name: '裂谷压差排砂泵',
        desc: '以耐压连杆泵清除裂谷深坑淤砂，释放极深层富铁硫碳矿带并增强矿井潮汐传动！',
        effectTag: '裂谷铁砂与硫碳产出 +20% · 矿井动力增幅升至 +24% · 砂碳上限 +20%',
        goalHint: '研究「裂谷压差排砂泵」开启深层铁砂硫碳富矿'
      }
    },
    {
      id: 'hot_blast_stove', tier: 4, name: '蓄热热风高炉',
      prereqs: ['bessemer_proto', 'mine_drainage_pump'], cost: { stone: 2600, cement: 255, steel: 1250, coal: 1850, gold: 11800, knowledge: 24000 },
      fireRelated: true,
      desc: '回收炉顶余热预热鼓风空气，双轴高炉铁矿增幅跃至 +12%/炉、煤燃炉效升至 +12%！',
      effectTag: '高炉铁矿增幅升至 +12%/炉 · 煤燃炉效升至 +12% · 精钢成品 +12%',
      goalHint: '研究「蓄热热风高炉」将高炉效率推至巅峰',
      ocean: {
        name: '超温回热裂隙炉',
        desc: '回收裂隙余热循环增压双轴热泉高炉，铁砂富集跃至 +12%/炉、硫碳炉效升至 +12%！',
        effectTag: '高炉铁砂增幅升至 +12%/炉 · 硫碳炉效升至 +12% · 合金钢成品 +12%',
        goalHint: '研究「超温回热裂隙炉」将热泉高炉推至巅峰'
      }
    },
    {
      id: 'rail_canal_grid', tier: 4, name: '铁轨运河干网',
      prereqs: ['grand_harbor_tech', 'crane_hoists'], cost: { lumber: 2500, cement: 270, steel: 1350, iron: 260, gold: 13200, knowledge: 26500 },
      desc: '在矿区与大港之间铺设熟铁轨道与宽阔运河网，被动商路与帝国税收稳步腾飞！',
      effectTag: '额外 +3 条被动商路 · 商路运量 +25% · 税收 +20% · 国库上限 +25%',
      goalHint: '研究「铁轨运河干网」贯通帝国物流与商路',
      ocean: {
        name: '深海导轨洋流网',
        desc: '在裂谷矿区与洋流总港之间架设合金钢导轨与加速流道，被动商路与海国税收稳步腾飞！',
        effectTag: '额外 +3 条被动商路 · 商路运量 +25% · 税收 +20% · 铭币上限 +25%',
        goalHint: '研究「深海导轨洋流网」贯通海国物流与商路'
      }
    },
    {
      id: 'mechanical_clock', tier: 4, name: '擒纵机械钟表',
      prereqs: ['grand_astrolabe', 'movable_type'], cost: { steel: 1550, glass: 180, iron: 280, gold: 14500, knowledge: 29500 },
      desc: '以精钢擒纵轮精准校准全帝国工时、历法与天体观测，百业协同效率整体跃升！',
      effectTag: '全局产出 +5% · 科学上限 +7% · 士气上限 +4%',
      goalHint: '研究「擒纵机械钟表」校准帝国精密工时',
      ocean: {
        name: '深海擒纵潮汐钟',
        desc: '以合金钢擒纵机构精准校准全海国工时与大潮周期，深海百业协同效率整体跃升！',
        effectTag: '全局产出 +5% · 博物上限 +7% · 士气上限 +4%',
        goalHint: '研究「深海擒纵潮汐钟」校准深海精密工时'
      }
    },
    {
      id: 'high_pressure_boiler', tier: 4, name: '高压蒸汽锅炉',
      prereqs: ['hot_blast_stove', 'mine_drainage_pump'], cost: { steel: 1750, cement: 310, glass: 185, coal: 2300, gold: 16000, knowledge: 32000 },
      fireRelated: true,
      desc: '用厚重铆接钢板锻造耐高压汽包与安全阀，解锁收官前置建筑「实验蒸汽锅炉」（+5 MW 强动力）！',
      effectTag: '解锁收官建筑「实验蒸汽锅炉」（+5 MW）· 动力网格全增幅 +10%',
      goalHint: '研究「高压蒸汽锅炉」解锁实验蒸汽锅炉',
      ocean: {
        name: '高压热泉压气机',
        desc: '用厚重铆接合金钢锻造超临界热泉压气舱与稳压阀，解锁收官前置建筑「热泉压气动力机」（+5 MW）！',
        effectTag: '解锁收官建筑「热泉压气动力机」（+5 MW）· 动力网格全增幅 +10%',
        goalHint: '研究「高压热泉压气机」解锁热泉压气动力机'
      }
    },
    {
      id: 'steel_dome_craft', tier: 4, name: '精钢穹顶工艺',
      prereqs: ['lighthouse_blueprint', 'hot_blast_stove', 'rail_canal_grid'], cost: { steel: 1950, cement: 340, glass: 210, gold: 17200, knowledge: 34000 },
      desc: '掌握大跨度精钢拱肋与镜面穹顶合拢工艺，住房涨价放缓、奇观造价立省 12%！',
      effectTag: '住房涨价指数 -0.015 · 奇观各阶造价 -12% · 钢/水泥/玻璃成品 +10%',
      goalHint: '研究「精钢穹顶工艺」加速完成四阶铁器奇观',
      ocean: {
        name: '深海钢肋穹顶艺',
        desc: '掌握抗深海巨压的合金钢拱肋与晶镜合拢工艺，礁居涨价放缓、穹顶造价立省 12%！',
        effectTag: '礁居涨价指数 -0.015 · 穹顶各阶造价 -12% · 钢/水泥/晶镜成品 +10%',
        goalHint: '研究「深海钢肋穹顶艺」加速完成四阶钢骨穹顶'
      }
    },
    {
      id: 'dawn_of_steam', tier: 4, name: '蒸汽机原型 · 蒸汽黎明',
      prereqs: ['high_pressure_boiler', 'steel_dome_craft', 'mechanical_clock'],
      requiresSteamBoiler: true,
      requiresWonderStage: 4,
      cost: { steel: 2600, cement: 420, glass: 250, coal: 3200, gold: 21000, knowledge: 37500 },
      fireRelated: true,
      desc: '在巍峨落成的星仪大图书馆与钢铁灯塔照耀下，实验蒸汽锅炉首次驱动曲柄活塞自主往复运转——帝国昂首迈向工业蒸汽时代！',
      effectTag: '完成第 3 时代收官仪式 · 导出工业/蒸汽时代传承档案',
      goalHint: '建好实验蒸汽锅炉并完工 4/4 铁器奇观后，研究「蒸汽机原型 · 蒸汽黎明」达成圆满收官！',
      ocean: {
        name: '热压涡轮原型 · 动力黎明',
        desc: '在璀璨落成的裂谷钢骨观测穹顶见证下，热泉压气动力机首次驱动深海自循环工业涡轮——深海帝国昂首迈向工业动力时代！',
        effectTag: '完成第 3 时代收官仪式 · 导出工业/动力时代传承档案',
        goalHint: '建好热泉压气动力机并完工 4/4 观测穹顶后，研究「热压涡轮原型 · 动力黎明」达成圆满收官！'
      }
    }
  ];

  // =========================================================================
  // 6. 四阶铁器奇观大工程
  // =========================================================================
  const WONDER_INFO = {
    landName: '星仪大图书馆与钢铁灯塔',
    landSubtitle: '横跨四阶的帝国钢铁巨构奇观，每完成一阶即获永久国运祝福，4/4 落成是蒸汽黎明收官前提。',
    oceanName: '裂谷钢骨观测穹顶',
    oceanSubtitle: '横跨四阶的深海钢骨巨构奇观，每完成一阶即获永久海国祝福，4/4 落成是动力黎明收官前提。'
  };

  const WONDER_STAGES = [
    {
      stage: 1,
      name: '水泥巨基',
      oceanName: '玄武水泥基盘',
      desc: '以数千吨钢筋灰浆水泥浇筑深埋岩床的巨型圆形基座，稳承万丈钢塔。',
      oceanDesc: '以数千吨钢骨火山灰水泥浇筑铆接裂谷岩床的圆形承压基盘，稳抗深海暗流。',
      cost: { stone: 2400, cement: 170, iron: 210, gold: 6500 },
      rewardTag: '永久：全基础资源上限 +12% · 科学上限 +5% · 士气上限 +5%',
      oceanRewardTag: '永久：全基础资源上限 +12% · 博物上限 +5% · 士气上限 +5%'
    },
    {
      stage: 2,
      name: '拱券书库回廊',
      oceanName: '深海钢肋拱架',
      desc: '筑起三层水泥拱券大图书馆回廊，收藏天下典籍与机械蓝图并广开商路。',
      oceanDesc: '架起三层合金钢承压拱肋与深海博物铭廊，汇聚四海晶典并贯通洋流干线。',
      cost: { cement: 240, steel: 980, glass: 125, gold: 10500, knowledge: 17500 },
      rewardTag: '永久：科学上限 +600 · 学院科学 +12% · 被动商路 +2 条',
      oceanRewardTag: '永久：博物上限 +600 · 深海博物学 +12% · 被动商路 +2 条'
    },
    {
      stage: 3,
      name: '精钢星仪穹架',
      oceanName: '晶镜压力穹壁',
      desc: '用精钢桁架与复合光学玻璃合拢星仪穹顶，内置传动巨轮向全帝国输送机械动力！',
      oceanDesc: '用合金钢桁架与厚壁耐压晶镜合拢深海观测穹壁，内置潮汐导轮输送强劲动力！',
      cost: { cement: 320, steel: 1550, glass: 180, gold: 14500, knowledge: 24500 },
      rewardTag: '永久：精钢/水泥/玻璃成品 +10% · 机械动力网格 +3 MW',
      oceanRewardTag: '永久：合金钢/水泥/晶镜成品 +10% · 潮汐动力网格 +3 MW'
    },
    {
      stage: 4,
      name: '镜光旋转灯塔 · 奇观落成',
      oceanName: '热泉声呐光核 · 穹顶落成',
      desc: '在塔巅安装精钢齿轮驱动的多面聚光旋转灯塔，光柱穿透百里照亮蒸汽工业黎明！',
      oceanDesc: '在穹顶中枢激活超导热泉声呐光核，辉光穿透海渊宣告深海工业动力黎明！',
      cost: { cement: 400, steel: 2250, glass: 230, coal: 2800, gold: 19500, knowledge: 32500 },
      rewardTag: '永久：全局产出 +8% · 解锁蒸汽黎明收官条件',
      oceanRewardTag: '永久：全局产出 +8% · 解锁动力黎明收官条件'
    }
  ];

  // =========================================================================
  // 7. 帝国政体（4 种帝国政体 + 初期松散城邦联盟 city_confederacy）
  // =========================================================================
  const GOVERNMENTS = [
    {
      id: 'city_confederacy',
      selectable: false,
      unlockTech: null,
      name: '松散城邦联盟',
      oceanName: '松散礁邦同盟',
      pros: '承继青铜时代遗风，早期无改制负担。',
      cons: '人口超过 16 后每多 1 人全局产出 -0.4%（最高 -15%），需研究行省总督制立制。',
      oceanPros: '承继深海青铜遗风，早期无改制负担。',
      oceanCons: '人口超过 16 后每多 1 人全局产出 -0.4%（最高 -15%），需研究海省总督制立制。'
    },
    {
      id: 'empire_monarchy',
      selectable: true,
      unlockTech: 'provincial_governor',
      name: '帝国君主',
      oceanName: '深海帝制',
      pros: '全军战力 +30%，行省围城占领常备驻军需求 -1，出征零厌战。',
      cons: '集权高压导致士气 -4%、学院科学 -5%。',
      oceanPros: '钢甲军力 +30%，海省围城占领驻军需求 -1，出征零厌战。',
      oceanCons: '集权高压导致士气 -4%、深海博物学 -5%。'
    },
    {
      id: 'guild_commonwealth',
      selectable: true,
      unlockTech: 'provincial_governor',
      name: '匠师公会',
      oceanName: '工匠商盟',
      pros: '熟铁/精钢/水泥/玻璃成品 +8%，税率上限升至 55% 且高税惩罚 -40%，集市商路优惠 +16%，并购行省省 15%。',
      cons: '重商轻武导致军力 -10%、学院科学 -6%。',
      oceanPros: '熟铁/合金钢/水泥/晶镜成品 +8%，税率上限 55% 且高税惩罚 -40%，广场商路优惠 +16%，并购海省省 15%。',
      oceanCons: '重商轻武导致军力 -10%、深海博物学 -6%。'
    },
    {
      id: 'republic',
      selectable: true,
      unlockTech: 'civic_republic',
      name: '共和议会',
      oceanName: '深海共和议会',
      pros: '学院科学 +15%，士气 +5%/上限 +5%，高税士气惩罚 -20%，外交归附行省门槛放宽。',
      cons: '议会掣肘导致全军战力 -12%。',
      oceanPros: '深海博物学 +15%，士气 +5%/上限 +5%，高税士气惩罚 -20%，外交归附海省门槛放宽。',
      oceanCons: '议会掣肘导致钢甲军力 -12%。'
    },
    {
      id: 'federation',
      selectable: true,
      unlockTech: 'continental_federation',
      name: '大陆联邦',
      oceanName: '深海诸省联邦',
      pros: '免除财政并购维护税与外交归附压力，每省红利升至 +4%，帝国大一统全局红利升至 +24%！',
      cons: '地方留成使帝国税收 -8%。',
      oceanPros: '免除财政并购维护税与外交归附压力，每海省红利升至 +4%，深海大一统全局红利升至 +24%！',
      oceanCons: '海省留成使帝国税收 -8%。'
    }
  ];

  // =========================================================================
  // 8. 周边三行省（三路径整合：占领 / 归附 / 并购 → 帝国大一统）
  // =========================================================================
  const PROVINCES = [
    {
      id: 'north_iron',
      name: '北境铁山省',
      oceanName: '黑烟囱矿省',
      specialty: '富铁煤炭 · 边防重镇',
      oceanSpecialty: '富铁硫碳 · 裂谷矿镇',
      mil: 86,
      hstl: 62,
      eco: 'iron_ore',
      unrest: 12,
      garrisonLock: 2,
      spyCost: 165,
      annexReqMorale: 104,
      annexMaxHstl: 26,
      annexCost: { gold: 1850, iron: 72 },
      purchaseGold: 4200,
      raidLoot: { gold: 165, iron_ore: 125, coal: 70 },
      yieldPerSec: { iron_ore: 1.5, coal: 0.9, gold: 1.0 }
    },
    {
      id: 'east_trade',
      name: '东海商贸省',
      oceanName: '洋流总商省',
      specialty: '通商巨埠 · 铸币丰盈',
      oceanSpecialty: '洋流商枢 · 铭币丰盈',
      mil: 110,
      hstl: 50,
      eco: 'gold',
      unrest: 10,
      garrisonLock: 3,
      spyCost: 195,
      annexReqMorale: 107,
      annexMaxHstl: 22,
      annexCost: { gold: 2400, glass: 55 },
      purchaseGold: 5400,
      raidLoot: { gold: 270, iron_ore: 85, coal: 55 },
      yieldPerSec: { gold: 2.4, iron_ore: 0.6, coal: 0.5 }
    },
    {
      id: 'south_granary',
      name: '南谷粮仓省',
      oceanName: '暖流藻海省',
      specialty: '沃野粮仓 · 石料充沛',
      oceanSpecialty: '暖流藻海 · 玄武充沛',
      mil: 62,
      hstl: 40,
      eco: 'food',
      unrest: 10,
      garrisonLock: 2,
      spyCost: 140,
      annexReqMorale: 101,
      annexMaxHstl: 30,
      annexCost: { gold: 1400, cement: 55 },
      purchaseGold: 3200,
      raidLoot: { gold: 140, food: 210, stone: 130, iron_ore: 65 },
      yieldPerSec: { food: 2.2, stone: 1.2, gold: 0.9 }
    }
  ];

  // =========================================================================
  // 9. 机械动力网格 4 大可开关模块（按严格优先级配电）
  // =========================================================================
  const POWER_MODULES = [
    {
      id: 'mines',
      mw: 2,
      name: '矿井机械传动',
      oceanName: '矿井潮汐传动',
      effect: '铁矿与煤炭产量 +18%',
      oceanEffect: '裂谷铁砂与硫碳产量 +18%'
    },
    {
      id: 'cement',
      mw: 2,
      name: '水泥机械搅炼',
      oceanName: '火山灰潮汐搅炼',
      effect: '灰浆水泥加工提速 +20%',
      oceanEffect: '火山灰水泥加工提速 +20%'
    },
    {
      id: 'craft',
      mw: 2,
      name: '精密工坊传动',
      oceanName: '精密工室潮汐传动',
      effect: '熟铁锭与光学玻璃提速 +18%',
      oceanEffect: '淬海熟铁与热泉晶镜提速 +18%'
    },
    {
      id: 'academy',
      mw: 3,
      name: '学院机械星仪',
      oceanName: '博物院潮汐星仪',
      effect: '观星台通电 (+950/+1200科限/座) · 科学 +15%（每台观星台 +1 MW）',
      oceanEffect: '观潮台通电 (+950/+1200博限/座) · 博物 +15%（每台观潮台 +1 MW）'
    }
  ];

  // =========================================================================
  // 10. 四季、天气、昼夜与袭扰模板
  // =========================================================================
  const DAYS_PER_SEASON = 20;
  const SECONDS_PER_DAY = 3.0;
  const DAY_CYCLE_SECONDS = 60.0;

  const SEASONS = [
    { id: 'spring', name: '春季', icon: '🌱', foodMult: 1.12, winterCold: false, summerHeat: false, desc: '春耕时节，粮产 +12%', oceanDesc: '暖流回升，轮作藻贝 +12%' },
    { id: 'summer', name: '夏季', icon: '☀',  foodMult: 1.08, winterCold: false, summerHeat: true,  desc: '日照充沛，商贸兴旺，偶发旱情', oceanDesc: '上层透光充沛，洋流商贸兴旺，偶发贫营养期' },
    { id: 'autumn', name: '秋季', icon: '🍂', foodMult: 1.18, winterCold: false, summerHeat: false, desc: '丰收收税季，粮产 +18%', oceanDesc: '丰沛洋流季，藻贝收成 +18%' },
    { id: 'winter', name: '冬季', icon: '❄',  foodMult: 0.78, winterCold: true,  summerHeat: false, desc: '寒冬凛冽，粮产 -22%，怕冷物种受影响', oceanDesc: '深海寒流涌动，藻贝 -22%，怕冷物种受影响' }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   landName: '晴朗', oceanName: '透亮暖流', icon: '☀',  prodMult: 1.00, moraleMod: 3,  isSunny: true,  isWet: false, isDrought: false, isCold: false },
    cloudy:  { id: 'cloudy',  landName: '多云', oceanName: '平稳暗流', icon: '☁',  prodMult: 1.00, moraleMod: 0,  isSunny: false, isWet: false, isDrought: false, isCold: false },
    rain:    { id: 'rain',    landName: '细雨', oceanName: '丰沛洋流', icon: '🌧', prodMult: 0.97, moraleMod: -3, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    storm:   { id: 'storm',   landName: '骤雨', oceanName: '深海浊流', icon: '⛈', prodMult: 0.92, moraleMod: -5, isSunny: false, isWet: true,  isDrought: false, isCold: false },
    drought: { id: 'drought', landName: '旱情', oceanName: '贫营养期', icon: '🏜', prodMult: 0.94, moraleMod: -4, isSunny: true,  isWet: false, isDrought: true,  isCold: false },
    snow:    { id: 'snow',    landName: '霜雪', oceanName: '深海寒流', icon: '❄',  prodMult: 0.90, moraleMod: -5, isSunny: false, isWet: false, isDrought: false, isCold: true  }
  };

  const RAID_TEMPLATES = {
    land: [
      { id: 'bandits',  name: '铁道劫掠帮',   power: 28, zone: 'citadel',    loot: { gold: 80, iron_ore: 45, coal: 28 }, sprite: 'enc_hyena' },
      { id: 'raiders',  name: '邻省轻甲游哨', power: 50, zone: 'steelworks', loot: { gold: 130, iron_ore: 75, coal: 48 }, sprite: 'enc_raptor' },
      { id: 'warband',  name: '敌省重装先锋', power: 78, zone: 'capital',    loot: { gold: 205, iron_ore: 105, coal: 72 }, sprite: 'enc_raptor' }
    ],
    ocean: [
      { id: 'sharks',   name: '海道掠食鲨群', power: 28, zone: 'citadel',    loot: { gold: 80, iron_ore: 45, coal: 28 }, sprite: 'enc_shark_early' },
      { id: 'raiders',  name: '裂谷劫掠甲团', power: 50, zone: 'steelworks', loot: { gold: 130, iron_ore: 75, coal: 48 }, sprite: 'enc_eurypterid' },
      { id: 'warband',  name: '敌省重甲先遣队', power: 78, zone: 'capital',  loot: { gold: 205, iron_ore: 105, coal: 72 }, sprite: 'enc_shark_early' }
    ]
  };

  // =========================================================================
  // 11. 族群风貌映射（水栖硬科幻零禁用干陆词 + 陆地多界物种适配）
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
        buildingNames.stone_townhouse = '菌石连屋';
        buildingNames.mechanized_farm = '铁犁菌园';
      } else if (isPlant) {
        buildingNames.stone_townhouse = '林石连屋';
      } else if (isAvian) {
        buildingNames.stone_townhouse = '高台石屋';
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
      stone: isAquatic ? '采玄武岩' : '开采石料',
      ore: isAquatic ? '采裂谷铁煤' : '掘铁煤矿'
    };
    if (isAquatic) manualLabels.ore = '采裂谷矿砂';

    return {
      theme: isAquatic ? 'ocean' : 'land',
      isAquatic,
      isFungi,
      isCarnivore,
      isPlant,
      isAvian,
      wonderName: isAquatic ? WONDER_INFO.oceanName : WONDER_INFO.landName,
      wonderSubtitle: isAquatic ? WONDER_INFO.oceanSubtitle : WONDER_INFO.landSubtitle,
      empireTitleSuffix: isAquatic ? '海国' : '帝国',
      mapOverviewKey: isAquatic ? 'map_iron_overview_ocean' : 'map_iron_overview_land',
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
    if (!gov) return { id: '', name: '', pros: '', cons: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: gov.id,
      name: (isAq && gov.oceanName) || gov.name,
      pros: (isAq && gov.oceanPros) || gov.pros,
      cons: (isAq && gov.oceanCons) || gov.cons
    };
  }

  function getProvinceDisplay(prov, profile) {
    if (!prov) return { id: '', name: '', specialty: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: prov.id,
      name: (isAq && prov.oceanName) || prov.name,
      specialty: (isAq && prov.oceanSpecialty) || prov.specialty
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
  // 12. 23 物种 + 9 类群 + 6 地形 + 早期印记 + 青铜/石器传承 完整数值引擎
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
      coalMult: 1.0,
      goldMult: 1.0,
      knowledgeMult: 1.0,
      gatherClickMult: 1.0,

      craftMult: 1.0,
      ironCraftMult: 1.0,
      steelCraftMult: 1.0,
      cementCraftMult: 1.0,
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
      tradeDiscountMult: 1.0,
      tradeVolumeMult: 1.0,

      moraleBonus: 0,
      overcrowdMoralePenaltyMult: 1.0,
      nightProdMult: 1.0,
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
        mods.craftMult *= 1.08;
        mods.buildCostMult *= 0.95;
        mods.terrainPenaltyImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '工业精炼 +8%、建造省 5%，免疫不利地形减产', 'pos');
        break;
      case 'carnivora':
        mods.armyPowerMult *= 1.16;
        mods.raidLootMult *= 1.18;
        mods.snowImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '军团战力 +16%、突袭战利品 +18%，严寒风雪不减速', 'pos');
        break;
      case 'reptilian':
        mods.foodConsumeMult *= 0.85;
        mods.raidLossMult *= 0.85;
        pushFx('类群共性', genus.sharedTrait.name, '人口口粮消耗 -15%，遭袭损失 -15%', 'pos');
        break;
      case 'avian':
        mods.stoneBuildCostMult *= 0.88;
        mods.raidWarnMult *= 2.0;
        pushFx('类群共性', genus.sharedTrait.name, '工程石料花费 -12%，外敌袭扰预警时间翻倍', 'pos');
        break;
      case 'insectoid':
        mods.costScaleDelta -= 0.01;
        mods.overcrowdMoralePenaltyMult *= 0.5;
        pushFx('类群共性', genus.sharedTrait.name, '建筑涨价指数 -0.01，大都会拥挤士气压力减半', 'pos');
        break;
      case 'aquatic_symbiotic':
        mods.foodMult *= 1.12;
        mods.craftMult *= 1.08;
        pushFx('类群共性', genus.sharedTrait.name, '藻贝产粮 +12%、深海工业精炼 +8%，免疫浊流士气减益', 'pos');
        break;
      case 'amphibian':
        mods.foodMult *= 1.10;
        mods.tradeVolumeMult *= 1.12;
        mods.gatherClickMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '粮产与商路运量 +10%/+12%，亲手采掘 +12%', 'pos');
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
        pushFx('类群共性', genus.sharedTrait.name, '菌肥循环令农场额外产粮 +12%，余粮腐败 -30%', 'pos');
        break;
    }

    // ----- B. 23 物种专属（2 正 + 1 负） -----
    switch (sp.id) {
      case 'homo_sapiens':
        mods.techCostMult *= 0.92;
        mods.allProdMult *= 1.02;
        mods.moraleBonus += 3;
        mods.armyPowerMult *= 0.90;
        pushFx('种族优点', '善于创造', '全科技花费 -8%', 'pos');
        pushFx('种族优点', '适应力强', '全帝国产出 +2%，基础士气 +3%', 'pos');
        pushFx('种族短板', '想法太多', '军团战力 -10%', 'neg');
        break;
      case 'homo_borealis':
        mods.winterPenaltyMult *= 0.50;
        mods.stoneMult *= 1.18;
        mods.oreMult *= 1.12;
        mods.coalMult *= 1.10;
        mods.steelCraftMult *= 1.08;
        mods.foodConsumeMult *= 1.15;
        pushFx('种族优点', '耐寒体格', '冬季减产减半，采石 +18%、铁煤采掘 +12%', 'pos');
        pushFx('种族优点', '打磨老手', '精钢冶炼成品 +8%', 'pos');
        pushFx('种族短板', '饭量大', '全帝国口粮消耗 +15%', 'neg');
        break;
      case 'lupine':
        mods.armyPowerMult *= 1.25;
        mods.tradeVolumeMult *= 1.18;
        mods.raidLootMult *= 1.22;
        mods.farmMult *= 0.85;
        pushFx('种族优点', '狼群围猎', '军团战力 +25%，突袭行省战利品 +22%', 'pos');
        pushFx('种族优点', '长途奔袭', '帝国商路运量 +18%', 'pos');
        pushFx('种族短板', '只爱吃肉', '农场农产 -15%', 'neg');
        break;
      case 'felid':
        mods.nightProdMult *= 1.20;
        mods.craftMult *= 1.08;
        mods.knowledgeMult *= 1.10;
        mods.lumberMult *= 0.88;
        mods.stoneMult *= 0.88;
        pushFx('种族优点', '夜行伏击', '夜晚全产出 +20%', 'pos');
        pushFx('种族优点', '手巧好奇', '工业精炼 +8%、学院科学 +10%', 'pos');
        pushFx('种族短板', '不爱苦力', '采木与采石速度 -12%', 'neg');
        break;
      case 'gecko':
        mods.raidLossMult *= 0.65;
        mods.stoneMult *= 1.12;
        mods.oreMult *= 1.12;
        mods.craftMult *= 1.08;
        mods.winterPenaltyMult *= 1.40;
        mods.summerProdBonus += 0.08;
        pushFx('种族优点', '变色伪装', '遭袭资源损失 -35%', 'pos');
        pushFx('种族优点', '飞檐走壁', '采石采铁 +12%，工业精炼 +8%', 'pos');
        pushFx('种族短板', '冷血怕冻', '冬季减产加重（夏季反增 +8%）', 'neg');
        break;
      case 'tortoisan':
        mods.raidLossMult *= 0.55;
        mods.capMult *= 1.18;
        mods.knowledgeMult *= 1.12;
        mods.popGrowthMult *= 0.85;
        mods.queueSpeedMult *= 0.85;
        pushFx('种族优点', '厚重龟壳', '遭袭损失 -45%，全帝国库容 +18%', 'pos');
        pushFx('种族优点', '长寿积累', '学院科学产出 +12%', 'pos');
        pushFx('种族短板', '慢性子', '人口增长与队列速度 -15%', 'neg');
        break;
      case 'corvid':
        mods.knowledgeCapMult *= 1.15;
        mods.knowledgeMult *= 1.08;
        mods.spoilageMult *= 0.50;
        mods.craftMult *= 1.08;
        mods.goldMult *= 1.08;
        mods.raidLossMult *= 1.18;
        pushFx('种族优点', '爱攒余粮', '科学上限 +15%、科学产出 +8%，粮仓腐败减半，税收 +8%', 'pos');
        pushFx('种族优点', '巧嘴造物', '工业精炼产出 +8%', 'pos');
        pushFx('种族短板', '骨头较脆', '遭袭损失 +18%', 'neg');
        break;
      case 'pterosaur':
        mods.tradeVolumeMult *= 1.25;
        mods.tradeDiscountMult *= 0.90;
        mods.allProdMult *= 1.04;
        mods.moraleBonus += 4;
        mods.oreMult *= 0.84;
        mods.coalMult *= 0.88;
        pushFx('种族优点', '乘风滑翔', '被动商路运量 +25%、采购优惠 10%', 'pos');
        pushFx('种族优点', '高氧肺活量', '全局产出 +4%，士气 +4%', 'pos');
        pushFx('种族短板', '怕钻山洞', '深井铁矿 -16%，煤矿竖井 -12%', 'neg');
        break;
      case 'antid':
        mods.popGrowthMult *= 1.30;
        mods.stoneMult *= 1.16;
        mods.oreMult *= 1.16;
        mods.coalMult *= 1.14;
        mods.buildCostMult *= 0.95;
        mods.techCostMult *= 1.10;
        pushFx('种族优点', '极速繁殖', '人口增长速度 +30%', 'pos');
        pushFx('种族优点', '擅长挖洞', '采石铁煤采矿 +16%、建筑造价 -5%', 'pos');
        pushFx('种族短板', '按部就班', '科技研究花费 +10%', 'neg');
        break;
      case 'mantis':
        mods.ironCraftMult *= 1.12;
        mods.steelCraftMult *= 1.10;
        mods.armyPowerMult *= 1.25;
        mods.raidLootMult *= 1.30;
        mods.housingCapMult *= 0.88;
        pushFx('种族优点', '快刀前肢', '熟铁 +12%、精钢 +10%，军团战力 +25%', 'pos');
        pushFx('种族优点', '以战养战', '突袭与击退战利品 +30%', 'pos');
        pushFx('种族短板', '独来独往', '住房人口上限 -12%', 'neg');
        break;
      case 'octigoran':
        mods.queueCapBonus = Math.max(mods.queueCapBonus, 2);
        mods.craftMult *= 1.10;
        mods.knowledgeMult *= 1.10;
        mods.fireSmeltCostMult *= 1.08;
        pushFx('种族优点', '八腕多开', '建造队列上限 +2（总计 7 格），深海工业精炼 +10%', 'pos');
        pushFx('种族优点', '变色交流', '深海博物学产出 +10%', 'pos');
        pushFx('种族短板', '离不开水', '深海超高温熔炼设施与工艺多花 8%', 'neg');
        break;
      case 'chlorosalamander':
        mods.sunnyFoodConsumeMult *= 0.75;
        mods.raidLossMult *= 0.60;
        mods.cloudyRainProdMult *= 0.88;
        pushFx('种族优点', '晒太阳顶饿', '晴朗白昼口粮消耗 -25%', 'pos');
        pushFx('种族优点', '断肢再生', '遭袭损失 -40%', 'pos');
        pushFx('种族短板', '怕阴雨天', '阴雨或霜雪天产出 -12%', 'neg');
        break;
      case 'teuthid':
        mods.nightProdMult *= 1.14;
        mods.knowledgeMult *= 1.12;
        mods.armyPowerMult *= 1.20;
        mods.raidLossMult *= 1.20;
        pushFx('种族优点', '发光交流', '暗海夜晚产出 +14%，深海博物学 +12%', 'pos');
        pushFx('种族优点', '成群结队', '钢甲卫团战力 +20%', 'pos');
        pushFx('种族短板', '身子软', '遭袭损失 +20%', 'neg');
        break;
      case 'carcinid':
        mods.raidLossMult *= 0.65;
        mods.armyPowerMult *= 1.18;
        mods.buildCostMult *= 0.94;
        mods.tradeVolumeMult *= 0.90;
        pushFx('种族优点', '重甲护身', '遭袭损失 -35%，钢甲战力 +18%', 'pos');
        pushFx('种族优点', '潮汐筑巢', '全海国建筑造价 -6%', 'pos');
        pushFx('种族短板', '横着走路', '洋流商路运量 -10%', 'neg');
        break;
      case 'arachnid':
        mods.glassCraftMult *= 1.12;
        mods.craftMult *= 1.08;
        mods.armyPowerMult *= 1.15;
        mods.winterPenaltyMult *= 1.35;
        pushFx('种族优点', '丝线巧手', '光学玻璃 +12%，全局工业精炼 +8%', 'pos');
        pushFx('种族优点', '耐心伏击', '军团战力 +15%', 'pos');
        pushFx('种族短板', '怕冷', '冬季减产额外加重', 'neg');
        break;
      case 'cetacean':
        mods.knowledgeMult *= 1.12;
        mods.tradeVolumeMult *= 1.25;
        mods.goldMult *= 1.12;
        mods.lumberMult *= 0.85;
        mods.stoneMult *= 0.85;
        pushFx('种族优点', '远距歌声', '深海博物学产出 +12%', 'pos');
        pushFx('种族优点', '大海为家', '洋流商路运量 +25%，铭币税收 +12%', 'pos');
        pushFx('种族短板', '深海巨躯', '采割巨藻与采掘玄武岩效率 -15%', 'neg');
        break;
      case 'laminarian':
        mods.raidLossMult *= 0.70;
        mods.weatherPenaltyMult *= 0.70;
        mods.popGrowthMult *= 1.18;
        mods.tradeVolumeMult *= 0.85;
        pushFx('种族优点', '潮汐感知', '恶劣海况与袭扰损失 -30%', 'pos');
        pushFx('种族优点', '连成一片', '人口增长速度 +18%', 'pos');
        pushFx('种族短板', '扎根海底', '外贸洋流商路运量 -15%', 'neg');
        break;
      case 'arborean':
        mods.capMult *= 1.14;
        mods.sappyStoneRate += 0.16;
        mods.knowledgeMult *= 1.12;
        mods.popGrowthMult *= 0.82;
        pushFx('种族优点', '根系连网', '全帝国库容 +14%，根系稳定产出石料', 'pos');
        pushFx('种族优点', '活得极久', '学院科学产出 +12%', 'pos');
        pushFx('种族短板', '长得太慢', '人口增长速度 -18%', 'neg');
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
        pushFx('种族优点', '电信号', '军团与要塞战力 +20%', 'pos');
        pushFx('种族优点', '捕食补给', '全粮产 +12%', 'pos');
        pushFx('种族短板', '扎根不动', '远途商路运量 -15%', 'neg');
        break;
      case 'lichenoid':
        mods.winterImmune = true;
        mods.droughtImmune = true;
        mods.stoneMult *= 1.16;
        mods.oreMult *= 1.12;
        mods.coalMult *= 1.10;
        mods.cementCraftMult *= 1.10;
        mods.stoneToFoodBonus = true;
        mods.popGrowthMult *= 0.88;
        pushFx('种族优点', '耐寒耐旱', '冬季与旱情完全不减产', 'pos');
        pushFx('种族优点', '溶石成土', '采石 +16%、铁煤 +12%、水泥 +10%，矿工化岩肥土产粮', 'pos');
        pushFx('种族短板', '长得极慢', '人口增长速度 -12%', 'neg');
        break;
      case 'mycelial':
        mods.knowledgeMult *= 1.12;
        mods.allProdMult *= 1.03;
        mods.spoilageMult *= 0.70;
        mods.sunnyDayProdMult *= 0.85;
        pushFx('种族优点', '全身相连', '学院科学 +12%，全帝国协作 +3%', 'pos');
        pushFx('种族优点', '分解万物', '余粮腐败额外 -30%', 'pos');
        pushFx('种族短板', '见不得光', '晴朗白昼产出 -15%（阴雨与夜间正常）', 'neg');
        break;
      case 'agaric':
        mods.popGrowthMult *= 1.25;
        mods.foodMult *= 1.12;
        mods.tradeVolumeMult *= 1.12;
        mods.knowledgeMult *= 0.88;
        pushFx('种族优点', '孢子云', '人口增长 +25%，商贸扩散 +12%', 'pos');
        pushFx('种族优点', '分解一切', '全粮产 +12%', 'pos');
        pushFx('种族短板', '不耐久', '科学积累 -12%', 'neg');
        break;
    }

    // ----- C. 6 大落脚地形 -----
    const applyHabPenalty = !mods.terrainPenaltyImmune;
    switch (hab.id) {
      case 'valley':
        mods.farmMult *= 1.14;
        mods.buildCostMult *= 0.96;
        pushFx('落脚地形', hab.name, isAq ? '藻园产出 +14%，工程造价 -4%' : '农场粮产 +14%，工程造价 -4%', 'env');
        break;
      case 'coastal':
        mods.tradeVolumeMult *= 1.15;
        mods.oreMult *= 1.10;
        mods.foodMult *= 1.06;
        pushFx('落脚地形', hab.name, isAq ? '洋流商路运量 +15%、裂谷铁脉 +10%、藻贝 +6%' : '海港商路运量 +15%、沿岸铁脉 +10%、渔粮 +6%', 'env');
        break;
      case 'highland':
        mods.oreMult *= 1.14;
        mods.coalMult *= 1.12;
        mods.stoneMult *= 1.10;
        if (applyHabPenalty) mods.farmMult *= 0.90;
        pushFx('落脚地形', hab.name, `${isAq ? '裂谷铁砂 +14%、硫碳 +12%、玄武 +10%' : '铁矿 +14%、煤炭 +12%、采石 +10%'}${applyHabPenalty ? (isAq ? '；藻产 -10%' : '；农产 -10%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'savanna':
        mods.armyPowerMult *= 1.15;
        mods.farmMult *= 1.08;
        if (applyHabPenalty) mods.lumberMult *= 0.84;
        pushFx('落脚地形', hab.name, `${isAq ? '军力 +15%、藻产 +8%' : '军力 +15%、农产 +8%'}${applyHabPenalty ? (isAq ? '；巨藻深木 -16%' : '；采木 -16%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'taiga':
        mods.popGrowthMult *= 1.20;
        mods.lumberMult *= 1.12;
        mods.winterExtraCold = applyHabPenalty;
        pushFx('落脚地形', hab.name, isAq ? '人口增长 +20%、巨藻深木 +12%（寒流更长）' : '人口增长 +20%、采木 +12%（寒季更长）', 'env');
        break;
      case 'desert':
        mods.stoneMult *= 1.16;
        mods.goldMult *= 1.08;
        mods.droughtChanceBonus += 0.25;
        if (applyHabPenalty) mods.lumberMult *= 0.80;
        pushFx('落脚地形', hab.name, `${isAq ? '采掘玄武 +16%、商税 +8%' : '采石 +16%、商税 +8%'}${applyHabPenalty ? (isAq ? '；藻林稀疏 -20%' : '；原木稀疏 -20%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
    }

    // ----- D. 史前早期印记 -----
    if (imprintIds.includes('fluid_membrane')) {
      mods.allProdMult *= 1.03;
      mods.gatherClickMult *= 1.10;
      pushFx('史前印记', '柔软薄皮', '全帝国基础产出 +3%，亲手采掘 +10%', 'pos');
    }
    if (imprintIds.includes('silicate_wall')) {
      mods.capMult *= 1.10;
      mods.raidLossMult *= 0.85;
      pushFx('史前印记', '坚硬外壳', '全帝国库容 +10%，遭袭损失 -15%', 'pos');
    }
    if (imprintIds.includes('chemosynthesis')) {
      mods.winterImmune = true;
      mods.stoneMult *= 1.06;
      mods.oreMult *= 1.08;
      mods.coalMult *= 1.08;
      pushFx('史前印记', '化能合成', isAq ? '寒流不减产，玄武 +6%、铁砂 +8%、硫碳 +8%' : '寒冬不减产，采石 +6%、铁矿 +8%、煤炭 +8%', 'pos');
    }
    if (imprintIds.includes('heterotrophy')) {
      mods.armyPowerMult *= 1.12;
      mods.raidLootMult *= 1.15;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '异养吞食', '军团战力 +12%、突袭收益 +15%、亲手采掘 +12%', 'pos');
    }

    // ----- E. 史前渡劫与前代奇观传承（青铜 / 石器） -----
    if (crises.length > 0) {
      const mBonus = Math.min(4, crises.length * 2);
      mods.moraleBonus += mBonus;
      pushFx('史前历练', `熬过 ${crises.length} 场大危机`, `远古血脉的坚韧：基础士气 +${mBonus}%`, 'env');
    }
    if (origin && origin.era2WonderStage >= 4) {
      mods.allProdMult *= 1.03;
      mods.goldMult *= 1.04;
      mods.moraleBonus += 2;
      pushFx('青铜传承', origin.era2WonderName || (isAq ? '深海青铜潮汐神殿' : '青铜太阳阶梯塔'), '继承青铜奇观荣光：全局产出 +3%、税收 +4%、士气 +2%', 'pos');
    } else if (origin && origin.era1WonderStage >= 4) {
      mods.allProdMult *= 1.02;
      mods.moraleBonus += 1;
      pushFx('石器传承', origin.era1WonderName || (isAq ? '潮汐玄武巨碑' : '巨石星阵'), '继承石器奇观荣光：全局产出 +2%、士气 +1%', 'pos');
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
  const PROVINCE_BY_ID = Object.fromEntries(PROVINCES.map(p => [p.id, p]));
  const POWER_MODULE_BY_ID = Object.fromEntries(POWER_MODULES.map(m => [m.id, m]));

  function isZoneUnlocked(zoneId, state) {
    if (!zoneId || zoneId === 'overview') return true;
    if (zoneId === 'capital' || zoneId === 'steelworks') return true;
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
      wildHint: '尚未开辟的帝国周边区域',
      oceanWildHint: '尚未开辟的海国周边海域'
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

  window.STARFIRE_IRON_DATA = {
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
    PROVINCES,
    PROVINCE_BY_ID,
    POWER_MODULES,
    POWER_MODULE_BY_ID,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    DAY_CYCLE_SECONDS,
    SEASONS,
    WEATHERS,
    RAID_TEMPLATES,
    getTribeProfile,
    getTechDisplay,
    getWonderStageDisplay,
    getGovDisplay,
    getProvinceDisplay,
    getPowerModuleDisplay,
    computeTraitModifiers,
    isZoneUnlocked,
    getZoneDisplayName,
    getZoneUnlockInfo
  };
})();
