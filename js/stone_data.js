// 星火 · 第 1 时代（石器时代）核心数据表、特质修正引擎与族群风貌映射
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;

  // =========================================================================
  // 1. 区域定义（与 docs/STONE_AGE_DESIGN.md 总览五区坐标严格对齐）
  // =========================================================================
  const ZONES = [
    { id: 'hearth', defaultName: '篝火聚落', overviewPos: [208, 124], hotspotR: 34, hint: '部落核心、住所、工坊与长老火塘', oceanHint: '海底部落核心、礁穴居所、礁石工坊与热泉议事礁' },
    { id: 'farm',   defaultName: '农田沃土', overviewPos: [96, 162],  hotspotR: 32, hint: '耕种农田、粮仓与引水灌溉', oceanHint: '潮汐藻贝田、冷流储鲜窖与洋流导流渠' },
    { id: 'forest', defaultName: '原始林地', overviewPos: [92, 68],   hotspotR: 32, hint: '采伐木材、拾取野果与林间资源', oceanHint: '采割巨藻韧木、采摘礁贝与珊瑚林资源' },
    { id: 'quarry', defaultName: '矿崖石场', overviewPos: [322, 68],  hotspotR: 32, hint: '开采石料、打制燧石与露天铜矿', oceanHint: '采掘玄武礁石、黑曜燧石与海底热泉铜脉' },
    { id: 'river',  defaultName: '河岸猎场', overviewPos: [322, 164], hotspotR: 32, hint: '渔猎取皮、木栅哨戒与派出探路队', oceanHint: '洋流捕鱼取皮、珊瑚哨戒阵与海沟探路队' }
  ];

  // 区域渐进解锁规则（开局仅开放营地与林地，河岸/矿崖/农田随关键科技逐一开辟）
  const ZONE_UNLOCK_RULES = {
    hearth: {
      techId: null,
      wildLabel: '初始营地',
      oceanWildLabel: '浅礁营地',
      wildHint: '刚落脚的荒野空地，先拾柴采果、点亮部落火种',
      oceanWildHint: '刚落脚的浅礁空地，先采摘礁贝、引通海底热泉'
    },
    forest: {
      techId: null,
      wildLabel: '原始林地',
      oceanWildLabel: '巨藻珊瑚林',
      wildHint: '天然古林，可采摘野果与拾取林下枯枝',
      oceanWildHint: '天然巨藻林，可采摘礁贝与捡取漂浮断藻'
    },
    river: {
      techId: 'club',
      wildLabel: '未探索荒野 · 河岸草滩',
      oceanWildLabel: '未探索水域 · 洋流海沟',
      wildHint: '水草丰美、鱼兽出没的河湾，配备趁手木棍后即可前往渔猎',
      oceanWildHint: '鱼蟹成群的深流海沟，削出礁骨长矛后即可前往围猎'
    },
    quarry: {
      techId: 'bone_tools',
      wildLabel: '未探索荒野 · 乱石岩崖',
      oceanWildLabel: '未探索水域 · 火山岩崖',
      wildHint: '陡峭岩壁间蕴藏黑燧石与石料，掌握骨石工具后即可开凿',
      oceanWildHint: '海底玄武岩壁蕴藏黑曜燧石，掌握贝刃与石器后即可采掘'
    },
    farm: {
      techId: 'farming',
      wildLabel: '未探索荒野 · 肥沃河谷',
      oceanWildLabel: '未探索水域 · 平坦礁坪',
      wildHint: '土质肥沃的溪畔谷地，掌握农耕之法后即可开垦沃土',
      oceanWildHint: '光照充足的潮汐礁坪，掌握藻贝养殖后即可围垦耕作'
    }
  };

  const TECH_UNLOCKS_ZONE = {
    club: 'river',
    bone_tools: 'quarry',
    farming: 'farm'
  };

  // =========================================================================
  // 2. 基础资源（6 项）与手工成品（3 项，无上限）
  // =========================================================================
  const BASE_RESOURCES = [
    { id: 'food',      defaultName: '食物', color: '#15803d', barCls: 'bg-emerald-600', textCls: 'text-emerald-800', baseCap: 180, initialUnlocked: true },
    { id: 'lumber',    defaultName: '木材', color: '#92400e', barCls: 'bg-amber-700',   textCls: 'text-amber-900',   baseCap: 180, initialUnlocked: true },
    { id: 'stone',     defaultName: '石料', color: '#57534e', barCls: 'bg-stone-600',   textCls: 'text-stone-700',   baseCap: 160, initialUnlocked: false },
    { id: 'furs',      defaultName: '毛皮', color: '#b45309', barCls: 'bg-orange-600',  textCls: 'text-orange-800',  baseCap: 120, initialUnlocked: false },
    { id: 'knowledge', defaultName: '知识', color: '#0f766e', barCls: 'bg-teal-600',    textCls: 'text-teal-800',    baseCap: 150, initialUnlocked: false },
    { id: 'copper',    defaultName: '铜矿', color: '#0e7490', barCls: 'bg-cyan-700',    textCls: 'text-cyan-800',    baseCap: 120, initialUnlocked: false }
  ];

  const CRAFT_RESOURCES = [
    {
      id: 'tools', defaultName: '石器骨具', textCls: 'text-amber-900',
      unlockTech: 'workshop_tech',
      recipe: { lumber: 14, stone: 18 },
      desc: '磨制石斧、骨针与木柄工具，用于工坊、灌溉与采矿建设。'
    },
    {
      id: 'rope', defaultName: '绳网织物', textCls: 'text-orange-900',
      unlockTech: 'cordage',
      recipe: { lumber: 12, furs: 10 },
      desc: '坚韧草绳、渔网与皮带，用于渔猎营、哨塔与高级工程。'
    },
    {
      id: 'brick', defaultName: '陶砖石坯', textCls: 'text-rose-900',
      unlockTech: 'pottery',
      recipe: { stone: 28, lumber: 10 },
      desc: '窑烧陶砖与修整石坯，用于图腾广场、高温陶窑与初铜冶炼。'
    }
  ];

  // =========================================================================
  // 3. 人口岗位（8 项）
  // =========================================================================
  const JOBS = [
    { id: 'idle',       defaultName: '闲置采集', uncapped: true,  unlockTech: 'shelter',         desc: '在营地周边拾柴采果（狼族闲置族人会自动出外打猎）。' },
    { id: 'farmer',     defaultName: '农民',     uncapped: true,  unlockTech: 'farming',         desc: '耕作食物，供养全族人口。' },
    { id: 'lumberjack', defaultName: '伐木工',   uncapped: true,  unlockTech: 'stone_axe',       desc: '砍伐木材并运回营地。' },
    { id: 'quarry',     defaultName: '石工',     uncapped: true,  unlockTech: 'quarrying',       desc: '开采石料；解锁探矿后顺带采集表层铜矿。' },
    { id: 'hunter',     defaultName: '渔猎手',   uncapped: false, unlockTech: 'cordage',         capBuilding: 'hunting_camp', capPerBld: 2, desc: '狩猎与捕捞，稳定产出食物与毛皮。' },
    { id: 'crafter',    defaultName: '工匠',     uncapped: false, unlockTech: 'workshop_tech',   capBuilding: 'workshop',     capPerBld: 1, desc: '在工坊自动把原材料打造成石器、绳网或陶砖。' },
    { id: 'scholar',    defaultName: '学者',     uncapped: false, unlockTech: 'oral_tradition',  capBuilding: 'elder_circle', capPerBld: 1, desc: '在长老火塘整理历法与经验，稳定产出知识。' },
    { id: 'guard',      defaultName: '守卫',     uncapped: false, unlockTech: 'watchtower_tech', capBuilding: 'palisade',     capPerBld: 2, desc: '巡逻防备猛兽袭扰，平时顺带捕猎并执行探路任务。' }
  ];

  // =========================================================================
  // 4. 建筑（14 项，横跨石器 3 阶段）
  // =========================================================================
  const BUILDINGS = [
    {
      id: 'housing', phase: 1, zone: 'hearth', defaultName: '简易窝棚',
      unlockTech: 'shelter', baseCost: { lumber: 24, stone: 12 }, costScale: 1.22,
      desc: '遮风挡雨的居所，每座提供 +2 人口上限。',
      effectShort: '+2 人口上限'
    },
    {
      id: 'farm', phase: 1, zone: 'farm', defaultName: '开垦农田',
      unlockTech: 'farming', baseCost: { lumber: 22, food: 18 }, costScale: 1.18,
      desc: '平整肥沃土地，每块提升农民产出 +20% 并额外提供少量基础收成。',
      effectShort: '农产 +20% · +0.6 食物/秒'
    },
    {
      id: 'lumber_camp', phase: 1, zone: 'forest', defaultName: '伐木营地',
      unlockTech: 'stone_axe', baseCost: { lumber: 30, stone: 18 }, costScale: 1.20,
      desc: '集中堆放原木与磨斧，每座 +12% 伐木效率、+120 木材上限。',
      effectShort: '木材 +12% · 上限 +120'
    },
    {
      id: 'quarry_pit', phase: 1, zone: 'quarry', defaultName: '采石坑',
      unlockTech: 'quarrying', baseCost: { lumber: 32, stone: 22 }, costScale: 1.20,
      desc: '开凿岩层取石，每座 +12% 采石效率、+120 石料上限。',
      effectShort: '石料 +12% · 上限 +120'
    },
    {
      id: 'shed', phase: 2, zone: 'hearth', defaultName: '储物棚',
      unlockTech: 'storage', baseCost: { lumber: 46, stone: 34 }, costScale: 1.22,
      desc: '防潮避雨的公用仓棚，大幅提高木材、石料、毛皮与铜矿上限。',
      effectShort: '木/石 +140 · 皮 +90 · 铜 +80 上限'
    },
    {
      id: 'granary', phase: 2, zone: 'farm', defaultName: '架空粮仓',
      unlockTech: 'storage', baseCost: { lumber: 42, stone: 28 }, costScale: 1.22,
      desc: '干爽防鼠的储粮仓，每座 +450 食物上限，首座使食物腐败减半。',
      effectShort: '食物上限 +450 · 腐败大幅降低'
    },
    {
      id: 'hunting_camp', phase: 2, zone: 'river', defaultName: '渔猎营棚',
      unlockTech: 'cordage', baseCost: { lumber: 48, furs: 14, rope: 2 }, costScale: 1.22,
      desc: '河岸林边的捕捞狩猎据点，每座 +2 渔猎手岗位、+12% 渔猎收获。',
      effectShort: '+2 渔猎手 · 渔猎 +12%'
    },
    {
      id: 'workshop', phase: 2, zone: 'hearth', defaultName: '石器工坊',
      unlockTech: 'workshop_tech', baseCost: { lumber: 56, stone: 52, tools: 2 }, costScale: 1.24,
      desc: '集中打制器物的作坊，每座 +1 工匠岗位、+12% 手工与打造效率。',
      effectShort: '+1 工匠 · 手工 +12%'
    },
    {
      id: 'irrigation', phase: 2, zone: 'farm', defaultName: '灌溉水渠',
      unlockTech: 'irrigation_tech', baseCost: { stone: 75, lumber: 45, tools: 3 }, costScale: 1.24,
      desc: '引水入田，每条水渠令农田/菌床/猎营产出 +35%，减轻干旱损失。',
      effectShort: '食源产出 +35% · 抗旱'
    },
    {
      id: 'elder_circle', phase: 2, zone: 'hearth', defaultName: '长老火塘',
      unlockTech: 'oral_tradition', baseCost: { lumber: 65, stone: 70, rope: 3 }, costScale: 1.24,
      desc: '族人夜话与刻石记事之地，每座 +1 学者岗位、+160 知识上限。',
      effectShort: '+1 学者 · 知识上限 +160'
    },
    {
      id: 'palisade', phase: 2, zone: 'river', defaultName: '木栅哨塔',
      unlockTech: 'watchtower_tech', baseCost: { lumber: 72, stone: 48, rope: 4 }, costScale: 1.24,
      desc: '加固营地外围并设高台望哨，每座 +2 守卫岗位、+25% 袭扰防御。',
      effectShort: '+2 守卫 · 守家 +25%'
    },
    {
      id: 'totem', phase: 3, zone: 'hearth', defaultName: '图腾广场',
      unlockTech: 'totem_rite', baseCost: { stone: 110, lumber: 85, brick: 4, furs: 35 }, costScale: 1.26,
      desc: '树立族群图腾与议事石台，每座 +10% 士气、+4% 士气上限。',
      effectShort: '士气 +10% · 士气上限 +4%'
    },
    {
      id: 'copper_mine', phase: 3, zone: 'quarry', defaultName: '露天铜矿井',
      unlockTech: 'prospecting', baseCost: { lumber: 105, stone: 130, tools: 6, rope: 4 }, costScale: 1.26,
      desc: '顺着孔雀石矿脉开掘，每座自动产出 +1.2 铜矿/秒，+120 铜矿上限。',
      effectShort: '+1.2 铜矿/秒 · 铜上限 +120'
    },
    {
      id: 'kiln', phase: 3, zone: 'hearth', defaultName: '高温陶窑',
      unlockTech: 'bronze_smelt', baseCost: { stone: 200, brick: 10, copper: 42, tools: 8 }, costScale: 1.32,
      fireRelated: true,
      desc: '鼓风提温的泥砖大窑，可炼出红亮初铜并开启石器时代收官仪式！',
      effectShort: '陶砖/铜产 +25% · 开启石器收官'
    }
  ];

  // =========================================================================
  // 5. 石器科技树（18 项，三阶段渐进解锁）
  // =========================================================================
  const TECHS = [
    // Tier 1: 原始营地
    {
      id: 'club', tier: 1, name: '打制木棍',
      prereqs: [], cost: { lumber: 10 },
      desc: '削尖树枝与硬木作为趁手工具，提高采集效率并能驱赶小兽。',
      effectTag: '手动采食/采木 +50% · 开辟河岸猎场',
      goalHint: '攒 10 木材研究「打制木棍」'
    },
    {
      id: 'bone_tools', tier: 1, name: '骨石工具',
      prereqs: ['club'], cost: { food: 16, lumber: 20 },
      desc: '用兽骨与燧石敲出锋利刃口，开始稳定采集石料。',
      effectTag: '解锁石料采集 · 开辟矿崖石场',
      goalHint: '研究「骨石工具」解锁石料'
    },
    {
      id: 'fire', tier: 1, name: '生火取暖',
      prereqs: ['bone_tools'], cost: { lumber: 28, stone: 16 },
      fireRelated: true,
      desc: '留住火种烤熟食物、照亮黑夜，大幅提升营地士气并省下口粮。',
      effectTag: '士气 +10% · 口粮消耗 -15% · 夜间保暖',
      goalHint: '研究「生火取暖」点亮部落篝火'
    },
    {
      id: 'shelter', tier: 1, name: '搭建住所',
      prereqs: ['bone_tools'], cost: { lumber: 34, stone: 22 },
      desc: '用木杆、树皮或礁石搭起遮风避雨的棚屋，真正聚族而居。',
      effectTag: '解锁窝棚、人口增长与岗位分工',
      goalHint: '研究「搭建住所」迎来首批族人'
    },
    {
      id: 'sundial', tier: 1, name: '巨石日晷',
      prereqs: ['fire', 'shelter'], cost: { lumber: 42, stone: 48 },
      desc: '立石观影、记录潮汐与寒暑，开启知识积累与四季历法。',
      effectTag: '解锁「知识」与历法 · 基础 +0.4 知识/秒',
      goalHint: '研究「巨石日晷」开启知识与四季'
    },

    // Tier 2: 农耕定居与村落分工
    {
      id: 'farming', tier: 2, name: '原始农耕',
      prereqs: ['shelter'], cost: { food: 35, lumber: 40, stone: 18 },
      desc: '留种播撒、堆肥育菌或熏肉囤粮，让食物来源不再全凭运气。',
      effectTag: '开辟农田沃土 · 解锁农田与食物岗位',
      goalHint: '研究「原始农耕」稳住部落粮食'
    },
    {
      id: 'stone_axe', tier: 2, name: '石斧伐木',
      prereqs: ['shelter'], cost: { lumber: 36, stone: 36 },
      desc: '绑紧磨光石斧，放倒粗壮大树或成片巨藻的效率成倍提高。',
      effectTag: '解锁伐木营与伐木工岗位',
      goalHint: '研究「石斧伐木」自动产木'
    },
    {
      id: 'quarrying', tier: 2, name: '开山采石',
      prereqs: ['shelter'], cost: { lumber: 40, stone: 44 },
      desc: '用木楔与石锤沿石缝撬裂岩壁，稳定获取优质建材。',
      effectTag: '解锁采石坑与石工岗位',
      goalHint: '研究「开山采石」稳定产石'
    },
    {
      id: 'storage', tier: 2, name: '仓储棚屋',
      prereqs: ['sundial', 'farming'], cost: { lumber: 65, stone: 55, knowledge: 25 },
      desc: '搭起防潮储物棚与架空粮仓，把丰收余粮留到寒冬。',
      effectTag: '解锁储物棚与粮仓（防腐败、大扩容）',
      goalHint: '研究「仓储棚屋」扩大库容并建粮仓'
    },
    {
      id: 'cordage', tier: 2, name: '编绳织网',
      prereqs: ['sundial'], cost: { food: 55, lumber: 55, knowledge: 22 },
      desc: '搓草皮韧丝为绳，织成捕鱼猎兽的大网并剥制实用毛皮。',
      effectTag: '解锁毛皮、绳网织物、渔猎营与渔猎手',
      goalHint: '研究「编绳织网」解锁毛皮与渔猎'
    },
    {
      id: 'workshop_tech', tier: 2, name: '部落工坊',
      prereqs: ['quarrying', 'cordage'], cost: { lumber: 80, stone: 85, knowledge: 42 },
      desc: '由巧手族人专门打磨骨石器与绳网，告别全靠临时拼凑。',
      effectTag: '解锁石器骨具、石器工坊与工匠岗位',
      goalHint: '研究「部落工坊」开启石器打造与自动工匠'
    },
    {
      id: 'oral_tradition', tier: 2, name: '口述传承',
      prereqs: ['sundial', 'storage'], cost: { food: 90, lumber: 70, knowledge: 55 },
      desc: '围坐火塘传授历法、草药与手艺，让族群经验代代相传。',
      effectTag: '解锁长老火塘、学者岗位 · 知识 +20%',
      goalHint: '研究「口述传承」培养专职学者'
    },
    {
      id: 'watchtower_tech', tier: 2, name: '哨戒守卫',
      prereqs: ['cordage', 'workshop_tech'], cost: { lumber: 95, stone: 75, knowledge: 62, tools: 3 },
      desc: '在河岸与林缘立起木栅瞭望台，轮班守夜并派出探路小队。',
      effectTag: '解锁木栅哨塔、守卫岗位与探路队',
      goalHint: '研究「哨戒守卫」建立防线与探路队'
    },

    // Tier 3: 村落繁荣与青铜前夜
    {
      id: 'irrigation_tech', tier: 3, name: '引水灌溉',
      prereqs: ['farming', 'workshop_tech'], cost: { lumber: 105, stone: 120, knowledge: 85, tools: 4 },
      desc: '挖渠引流河水或潮汐，旱季也能保住满满粮仓。',
      effectTag: '解锁灌溉水渠（农产 +35% 且抗旱）',
      goalHint: '研究「引水灌溉」大幅提高产粮'
    },
    {
      id: 'pottery', tier: 3, name: '制陶烧砖',
      prereqs: ['storage', 'workshop_tech'], cost: { stone: 135, lumber: 95, knowledge: 105, tools: 5 },
      fireRelated: true,
      desc: '捏泥入火烧成陶罐与硬砖，储物更稳，也能承受更高窑温。',
      effectTag: '解锁陶砖石坯 · 全基础资源上限 +30%',
      goalHint: '研究「制陶烧砖」解锁陶砖并提升全库容'
    },
    {
      id: 'totem_rite', tier: 3, name: '图腾祭典',
      prereqs: ['oral_tradition', 'pottery'], cost: { food: 180, furs: 55, knowledge: 135, brick: 4 },
      desc: '竖立氏族图腾、举办丰收祭典，凝聚全族人心大幅鼓舞干劲。',
      effectTag: '解锁图腾广场与主动「丰收祭典」鼓舞',
      goalHint: '研究「图腾祭典」修建图腾广场提振士气'
    },
    {
      id: 'prospecting', tier: 3, name: '原始探矿',
      prereqs: ['quarrying', 'pottery', 'watchtower_tech'], cost: { stone: 170, knowledge: 165, tools: 7, rope: 6 },
      desc: '辨认岩壁中翠绿的孔雀石与自然铜块，迈出金属时代第一步。',
      effectTag: '解锁「铜矿」与露天铜矿井 · 石工兼采铜',
      goalHint: '研究「原始探矿」开采铜矿'
    },
    {
      id: 'bronze_smelt', tier: 3, name: '初铜冶炼',
      prereqs: ['prospecting', 'totem_rite'], cost: { knowledge: 260, copper: 75, brick: 10, tools: 10 },
      fireRelated: true,
      desc: '在鼓风高温陶窑里熔炼孔雀石，浇铸出第一批闪耀金红光泽的铜器！',
      effectTag: '解锁高温陶窑 · 开启第 1 时代收官仪式',
      goalHint: '研究「初铜冶炼」并建造高温陶窑迈向青铜时代！'
    }
  ];

  // =========================================================================
  // 6. 四季、天气与昼夜规则
  // =========================================================================
  const DAYS_PER_SEASON = 20;
  const SECONDS_PER_DAY = 3.0;
  const DAY_CYCLE_SECONDS = 60.0; // 0..0.62 白昼, 0.62..1.0 夜晚

  const SEASONS = [
    { id: 'spring', name: '春季', icon: '🌱', foodMult: 1.12, winterCold: false, summerHeat: false, desc: '万物复苏，食物产出 +12%', oceanDesc: '暖流回升，藻贝产出 +12%' },
    { id: 'summer', name: '夏季', icon: '☀',  foodMult: 1.08, winterCold: false, summerHeat: true,  desc: '日照充沛，作物生长快，偶发酷旱', oceanDesc: '上层透光充沛，藻贝生长快，偶发贫营养期' },
    { id: 'autumn', name: '秋季', icon: '🍂', foodMult: 1.20, winterCold: false, summerHeat: false, desc: '丰收时节，食物收获 +20%', oceanDesc: '丰沛洋流季，海产收获 +20%' },
    { id: 'winter', name: '冬季', icon: '❄',  foodMult: 0.72, winterCold: true,  summerHeat: false, desc: '寒风凛冽，农产 -28%，怕冷物种更受影响', oceanDesc: '深海寒流涌动，藻贝 -28%，怕冷物种更受影响' }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   landName: '晴暖', oceanName: '透亮暖流', icon: '☀',  prodMult: 1.04, moraleMod: 4,   isSunny: true,  isWet: false, isDrought: false, isCold: false },
    cloudy:  { id: 'cloudy',  landName: '多云', oceanName: '平稳暗流', icon: '☁',  prodMult: 1.00, moraleMod: 0,   isSunny: false, isWet: false, isDrought: false, isCold: false },
    rain:    { id: 'rain',    landName: '小雨', oceanName: '丰沛洋流', icon: '🌧', prodMult: 0.96, moraleMod: -4,  isSunny: false, isWet: true,  isDrought: false, isCold: false },
    storm:   { id: 'storm',   landName: '暴雨', oceanName: '海底浊流', icon: '⛈', prodMult: 0.88, moraleMod: -8,  isSunny: false, isWet: true,  isDrought: false, isCold: false },
    drought: { id: 'drought', landName: '干旱', oceanName: '贫营养期', icon: '🏜', prodMult: 0.92, moraleMod: -5,  isSunny: true,  isWet: false, isDrought: true,  isCold: false },
    snow:    { id: 'snow',    landName: '风雪', oceanName: '深海寒流', icon: '❄',  prodMult: 0.86, moraleMod: -6,  isSunny: false, isWet: false, isDrought: false, isCold: true  }
  };

  // =========================================================================
  // 7. 探路队任务与袭扰模板
  // =========================================================================
  const SCOUT_MISSIONS = [
    {
      id: 'forage', name: '近郊寻食', oceanName: '浅礁寻贝', minGuards: 1, baseDuration: 22,
      desc: '派守卫沿周边巡查采集野果、猎物与零散木料。',
      oceanDesc: '派礁阵守卫巡游浅礁坪，采收贝类、海鱼与漂浮海藻韧木。',
      rewards: { food: [48, 82], lumber: [25, 48] }
    },
    {
      id: 'hunt_furs', name: '远野狩猎', oceanName: '深沟围猎', minGuards: 2, baseDuration: 34,
      desc: '深入猎场追猎大兽，带回大批毛皮与肉食。',
      oceanDesc: '深入海底海沟追猎大型海兽，带回大批海兽韧皮与贝肉。',
      rewards: { food: [65, 110], furs: [28, 52], knowledge: [12, 22] }
    },
    {
      id: 'ore_survey', name: '矿崖勘探', oceanName: '热泉探矿', minGuards: 2, baseDuration: 42,
      desc: '踏勘远方岩崖与古迹，带回石料、知识与矿石样本。',
      oceanDesc: '沿海底热泉裂隙与远方火山岩壁勘查，带回礁石、记事与热泉铜矿样本。',
      rewards: { stone: [65, 115], knowledge: [26, 46], copper: [18, 36] }
    }
  ];

  const RAID_TEMPLATES = {
    land: [
      { id: 'boar',    name: '饥饿野猪群', power: 16, zone: 'farm',   loot: { food: 42, furs: 16 }, sprite: 'enc_hyena' },
      { id: 'wolves',  name: '荒野掠食兽群', power: 26, zone: 'river',  loot: { food: 65, furs: 26 }, sprite: 'enc_raptor' },
      { id: 'raiders', name: '流浪抢掠猎团', power: 38, zone: 'hearth', loot: { food: 80, stone: 45, furs: 30, tools: 2 }, sprite: 'enc_hyena' }
    ],
    ocean: [
      { id: 'shark',   name: '巡游古鲨群', power: 16, zone: 'river',  loot: { food: 48, furs: 16 }, sprite: 'enc_shark_early' },
      { id: 'crab',    name: '巨螯礁蟹群', power: 26, zone: 'farm',   loot: { food: 65, stone: 35 }, sprite: 'enc_eurypterid' },
      { id: 'squid',   name: '深沟掠食群', power: 38, zone: 'hearth', loot: { food: 85, furs: 32, tools: 2 }, sprite: 'enc_shark_early' }
    ]
  };

  // =========================================================================
  // 8. 族群风貌与机制适配（水栖 / 真菌 / 食肉 / 植物 / 鸟类）
  // =========================================================================
  function getTribeProfile(origin) {
    const spId = origin && origin.speciesId ? origin.speciesId : 'homo_sapiens';
    const isAquatic = SHARED.isAquaticSpecies(spId);
    const isFungi = SHARED.isFungiSpecies(spId);
    const isCarnivore = SHARED.isCarnivoreSpecies(spId);
    const isPlant = SHARED.isPlantSpecies(spId);
    const isAvian = SHARED.isAvianSpecies(spId);

    const resNames = {
      food: isAquatic ? '海藻贝肉' : (isFungi ? '菌落养分' : (isCarnivore ? '猎物肉食' : '食物')),
      lumber: isAquatic ? '海藻韧木' : (isPlant ? '枯枝韧木' : '木材'),
      stone: isAquatic ? '玄武礁石' : '石料',
      furs: isAquatic ? '海兽韧皮' : (isPlant ? '韧皮纤维' : '毛皮'),
      knowledge: isAquatic ? '潮汐记事' : '知识',
      copper: isAquatic ? '热泉铜矿' : '铜矿'
    };

    const craftNames = {
      tools: isAquatic ? '骨礁工具' : '石器骨具',
      rope: isAquatic ? '海藻绳网' : (spId === 'arachnid' ? '蛛丝绳网' : '绳网织物'),
      brick: isAquatic ? '火山岩砖' : '陶砖石坯'
    };

    const craftDescs = isAquatic ? {
      tools: '打磨玄武石刃、硬骨凿与贝壳刮刀，用于礁石工坊、洋流导流与海底采矿。',
      rope: '巨藻韧纤维搓成的强韧海索与捕鱼大网，用于洋流渔猎站、珊瑚哨戒阵与深海工程。',
      brick: '海底热泉沉淀矿质与火山灰胶结硬化的耐压石砖，用于潮汐石碑、热泉熔铸室与初铜锻压。'
    } : {};

    const buildingNames = {
      housing: isAquatic
        ? (spId === 'laminarian' ? '藻林根穴' : '礁穴居所')
        : (isFungi ? '菌丝巢室' : (isPlant ? '树丛居所' : (isAvian ? '高枝巢屋' : '简易窝棚'))),
      farm: isAquatic
        ? '潮汐藻贝田'
        : (isFungi ? '腐木菌床' : (isCarnivore ? '烟熏狩猎架' : (isPlant ? '日光沃土畦' : '开垦农田'))),
      lumber_camp: isAquatic ? '巨藻采收站' : (isPlant ? '枯枝林场' : '伐木营地'),
      quarry_pit: isAquatic ? '火山岩矿坑' : '采石坑',
      shed: isAquatic ? '礁岩储藏洞' : '储物棚',
      granary: isAquatic ? '冷流储鲜窖' : (isFungi ? '孢子营养窖' : (isCarnivore ? '熏肉冷窖' : '架空粮仓')),
      hunting_camp: isAquatic ? '洋流渔猎站' : (isCarnivore ? '围猎大营' : '渔猎营棚'),
      workshop: isAquatic ? '礁石工坊' : '石器工坊',
      irrigation: isAquatic ? '洋流导流渠' : (isFungi ? '湿润滴灌沟' : '灌溉水渠'),
      elder_circle: isAquatic ? '热泉议事礁' : (isFungi ? '菌网中枢' : '长老火塘'),
      palisade: isAquatic ? '珊瑚哨戒阵' : '木栅哨塔',
      totem: isAquatic ? '潮汐石碑' : '图腾广场',
      copper_mine: isAquatic ? '热泉铜矿口' : '露天铜矿井',
      kiln: isAquatic ? '热泉熔铸室' : '高温陶窑'
    };

    const buildingDescs = isAquatic ? {
      housing: '用珊瑚石块与巨藻索搭出避流礁穴，每座提供 +2 人口上限。',
      farm: '在礁坪围出潮汐藻贝田，每片提升藻贝农产出 +20% 并提供稳定基础收成。',
      lumber_camp: '集中捆扎巨藻茎柄与打磨礁刃，每座 +12% 采藻效率、+120 海藻韧木上限。',
      quarry_pit: '沿海底玄武岩壁撬采礁石，每座 +12% 采礁效率、+120 玄武礁石上限。',
      shed: '开凿在礁岩壁里的公用储藏洞，大幅提高海藻韧木、礁石、韧皮与铜矿上限。',
      granary: '引深海冷流循环保鲜的珊瑚玄武穹顶窖，每座 +450 海藻贝肉上限，首座使腐败减半。',
      hunting_camp: '设在海沟洋流口的捕捞据点，每座 +2 深海渔手岗位、+12% 捕捞收获。',
      workshop: '以玄武礁砧与巨砗磲台搭建的海底工坊，每座 +1 工匠岗位、+12% 打造效率。',
      irrigation: '开凿礁石导流沟把富营养洋流引入藻贝田，每条令藻贝产出 +35%，减轻贫营养期损失。',
      elder_circle: '围绕海底热泉的议事礁台，以声波、变色与刻石记事，每座 +1 观潮长老、+160 潮汐记事上限。',
      palisade: '布设棘刺珊瑚礁阵与发光珍珠哨塔，每座 +2 礁阵守卫岗位、+25% 袭扰防御。',
      totem: '竖起刻满族群记忆的潮汐石碑与发光纹环，每座 +10% 士气、+4% 士气上限。',
      copper_mine: '顺着海底热泉裂隙开采富铜硫化物矿脉，每座自动产出 +1.2 热泉铜矿/秒，+120 上限。',
      kiln: '扣在超高温海底热泉裂隙上的封闭玄武岩熔铸室，可提纯锻压出首批赤铜并开启石器时代收官仪式！'
    } : {};

    const buildingShortFx = isAquatic ? {
      farm: '藻贝 +20% · +0.6 贝肉/秒',
      lumber_camp: '藻木 +12% · 上限 +120',
      quarry_pit: '礁石 +12% · 上限 +120',
      shed: '藻/石 +140 · 皮 +90 · 铜 +80 上限',
      granary: '贝肉上限 +450 · 冷流保鲜',
      hunting_camp: '+2 深海渔手 · 捕捞 +12%',
      irrigation: '藻贝产出 +35% · 抗贫营养',
      elder_circle: '+1 观潮长老 · 记事上限 +160',
      palisade: '+2 礁阵守卫 · 守家 +25%',
      copper_mine: '+1.2 热泉铜矿/秒 · 上限 +120',
      kiln: '岩砖/铜产 +25% · 开启石器收官'
    } : {};

    const jobNames = {
      idle: spId === 'lupine' ? '游猎闲众' : (isAquatic ? '浅礁采集' : '闲置采集'),
      farmer: isAquatic ? '藻贝农' : (isCarnivore ? '烟熏猎手' : (isPlant ? '育土园丁' : '农民')),
      lumberjack: isAquatic ? '采藻工' : (isPlant ? '整枝工' : '伐木工'),
      quarry: isAquatic ? '礁石工' : '石工',
      hunter: isAquatic ? '深海渔手' : (isCarnivore ? '围猎手' : '渔猎手'),
      crafter: '工匠',
      scholar: isAquatic ? '观潮长老' : '学者',
      guard: isAquatic ? '礁阵守卫' : '守卫'
    };

    const jobDescs = isAquatic ? {
      idle: '在礁穴周边巡游采摘礁贝与漂浮海藻韧木。',
      farmer: '照料潮汐藻贝田，稳定培育巨藻与贝类供养全族。',
      lumberjack: '挥舞礁刃收割巨藻茎柄并捆扎运回礁穴。',
      quarry: '采掘海底玄武礁石；解锁热泉探矿后顺带采集热泉铜矿。',
      hunter: '在海沟洋流张网捕鱼与追猎海兽，稳定产出海藻贝肉与海兽韧皮。',
      crafter: '在礁石工坊自动把原材料打造成骨礁工具、海藻绳网或火山岩砖。',
      scholar: '在热泉议事礁观测潮汐、刻石整理海流历法与经验，稳定产出潮汐记事。',
      guard: '驻守珊瑚哨戒阵防备深海掠食者，平时顺带捕捞并执行海沟探路任务。'
    } : {};

    const zoneNames = {
      hearth: isAquatic ? '热泉礁穴聚落' : (isFungi ? '菌网母巢' : '篝火聚落'),
      farm: isAquatic ? '潮汐藻贝田' : (isFungi ? '腐木菌床' : (isCarnivore ? '烟熏狩猎营' : '农田沃土')),
      forest: isAquatic ? '巨藻珊瑚林' : (isPlant ? '共生古林' : '原始林地'),
      quarry: isAquatic ? '火山岩矿崖' : '矿崖石场',
      river: isAquatic ? '洋流渔猎海沟' : '河岸猎场'
    };

    const zoneHints = isAquatic ? {
      hearth: '海底部落核心、礁穴居所、礁石工坊与热泉议事礁',
      farm: '潮汐藻贝田、冷流储鲜窖与洋流导流渠',
      forest: '采割巨藻韧木、采摘礁贝与珊瑚林资源',
      quarry: '采掘玄武礁石、黑曜燧石与海底热泉铜脉',
      river: '洋流捕鱼取皮、珊瑚哨戒阵与海沟探路队'
    } : {};

    const manualLabels = {
      food: isAquatic ? '捕捞藻贝' : (isFungi ? '收集腐殖' : (isCarnivore ? '林间捕猎' : '采集野果')),
      lumber: isAquatic ? '割海藻木' : (isPlant ? '拾取枯枝' : '拾取木柴'),
      stone: isAquatic ? '敲玄武礁' : '采集石块',
      hunt: isAquatic ? '追猎海兽' : '出外狩猎'
    };

    const techOverrides = isAquatic ? {
      club: {
        name: '礁骨长矛',
        desc: '削尖硬骨与玄武岩片，捕猎海鱼海兽更顺手，并能驱赶深海小兽。',
        effectTag: '手动捕捞/采藻 +50% · 开辟洋流渔猎海沟',
        goalHint: '攒 10 海藻韧木研究「礁骨长矛」'
      },
      bone_tools: {
        name: '贝刃与石器',
        desc: '用坚硬贝壳和火山岩片做成刮刀与凿具，开启采岩与礁穴。',
        effectTag: '解锁玄武礁石采集 · 开辟火山岩矿崖',
        goalHint: '研究「贝刃与石器」解锁玄武礁石'
      },
      fire: {
        name: '引热泉取暖',
        desc: '围拢海底热泉烟囱加热食物、点亮暗海，提振士气并省下口粮。',
        effectTag: '士气 +10% · 口粮消耗 -15% · 暗海保暖照明',
        goalHint: '研究「引热泉取暖」点亮海底热泉'
      },
      shelter: {
        name: '营建礁穴',
        desc: '用珊瑚石块与巨藻索搭出避流礁穴，迎来首批族人。',
        effectTag: '解锁礁穴居所、人口增长与岗位分工',
        goalHint: '研究「营建礁穴」迎来首批族人'
      },
      sundial: {
        name: '潮汐石标',
        desc: '立起测潮石柱记录涨落潮与月相周期，开启潮汐记事与海流历法。',
        effectTag: '解锁「潮汐记事」与海流历法 · 基础 +0.4 记事/秒',
        goalHint: '研究「潮汐石标」开启潮汐记事与四季'
      },
      farming: {
        name: '潮汐藻贝养殖',
        desc: '在礁坪围出潮汐藻贝田，稳定培育巨藻与贝类。',
        effectTag: '开辟潮汐藻贝田 · 解锁藻贝田与藻贝农',
        goalHint: '研究「潮汐藻贝养殖」稳住部落海产'
      },
      stone_axe: {
        name: '礁刃采藻',
        desc: '用锋利玄武岩片收割坚韧巨藻柄，大幅提升建材产量。',
        effectTag: '解锁巨藻采收站与采藻工岗位',
        goalHint: '研究「礁刃采藻」自动采收海藻韧木'
      },
      quarrying: {
        name: '采掘火山岩',
        desc: '用石楔撬开海底玄武岩壁，源源不断开采礁石。',
        effectTag: '解锁火山岩矿坑与礁石工岗位',
        goalHint: '研究「采掘火山岩」稳定开采玄武礁石'
      },
      storage: {
        name: '开凿礁岩储洞',
        desc: '掏挖礁岩储藏洞与冷流储鲜窖，大幅提高全资源库容。',
        effectTag: '解锁礁岩储藏洞与冷流储鲜窖（保鲜、大扩容）',
        goalHint: '研究「开凿礁岩储洞」扩大库容并建冷流窖'
      },
      cordage: {
        name: '海藻索网',
        desc: '把巨藻纤维搓成强韧海索与捕鱼大网，提升洋流捕捞与海兽韧皮收益。',
        effectTag: '解锁海兽韧皮、海藻绳网、洋流渔猎站与深海渔手',
        goalHint: '研究「海藻索网」解锁海兽韧皮与深海捕捞'
      },
      workshop_tech: {
        name: '礁石工坊',
        desc: '建起专门的礁砧工坊，安排工匠持续打造骨礁工具与海藻索网。',
        effectTag: '解锁骨礁工具、礁石工坊与工匠岗位',
        goalHint: '研究「礁石工坊」开启骨礁工具与自动工匠'
      },
      oral_tradition: {
        name: '光波刻石传承',
        desc: '在热泉议事礁用声波、变色与贝石刻痕记录历法与手艺，代代相传。',
        effectTag: '解锁热泉议事礁、观潮长老岗位 · 记事 +20%',
        goalHint: '研究「光波刻石传承」培养观潮长老'
      },
      watchtower_tech: {
        name: '珊瑚哨戒阵',
        desc: '布设珊瑚礁哨戒阵并派驻守卫，抵御深海掠食者并派海沟探路队。',
        effectTag: '解锁珊瑚哨戒阵、礁阵守卫与海沟探路队',
        goalHint: '研究「珊瑚哨戒阵」建立海底防线与探路队'
      },
      irrigation_tech: {
        name: '洋流导流渠',
        desc: '开凿礁石导流沟把富营养洋流引入藻贝田，大幅增产。',
        effectTag: '解锁洋流导流渠（藻贝产出 +35% · 抗贫营养）',
        goalHint: '研究「洋流导流渠」大幅提高藻贝产出'
      },
      pottery: {
        name: '热泉胶结石砖',
        desc: '利用海底热泉沉淀的矿质与火山灰胶结硬化成耐压石砖与储罐，全库容 +30%。',
        effectTag: '解锁火山岩砖 · 全基础资源上限 +30%',
        goalHint: '研究「热泉胶结石砖」解锁火山岩砖并扩容'
      },
      totem_rite: {
        name: '潮汐碑铭',
        desc: '竖起刻满族群记忆的潮汐石碑，举行丰潮庆典提振全族士气。',
        effectTag: '解锁潮汐石碑与主动「丰潮庆典」鼓舞',
        goalHint: '研究「潮汐碑铭」竖立潮汐石碑提振士气'
      },
      prospecting: {
        name: '热泉探矿',
        desc: '顺着海底热泉裂隙寻觅富铜硫化物矿脉，开启铜矿开采。',
        effectTag: '解锁「热泉铜矿」与热泉铜矿口 · 礁石工兼采铜',
        goalHint: '研究「热泉探矿」开采热泉铜矿'
      },
      bronze_smelt: {
        name: '热泉裂隙炼铜',
        desc: '利用超高温海底热泉裂隙，在封闭玄武岩熔铸室里提纯铜矿并锻压出首批铜器！',
        effectTag: '解锁热泉熔铸室 · 开启第 1 时代收官仪式',
        goalHint: '研究「热泉裂隙炼铜」并建造热泉熔铸室迈向青铜时代！'
      }
    } : {
      farming: isFungi
        ? { name: '腐木堆肥', desc: '建造腐木菌床自动分解木屑落叶成养分，无需专职农民！', effectTag: '解锁腐木菌床自动产粮（无需农民）' }
        : (isCarnivore
          ? { name: '烟熏囤肉', desc: '搭起烟熏狩猎架大幅减少肉食腐败，强化全族围猎收获。', effectTag: '解锁烟熏狩猎架与烟熏猎手岗位' }
          : null)
    };

    return {
      theme: isAquatic ? 'ocean' : 'land',
      isAquatic,
      isFungi,
      isCarnivore,
      isPlant,
      isAvian,
      hideFarmer: isFungi,
      useCompost: isFungi,
      useSmokehouse: isCarnivore,
      idleAutoHunt: spId === 'lupine',
      mapOverviewKey: isAquatic ? 'map_stone_overview_ocean' : 'map_stone_overview_land',
      fallbackOverviewKey: isAquatic ? 'map_ocean_den' : (isFungi ? 'map_fungal_underworld' : 'map_ceno_grassland'),
      resNames,
      craftNames,
      craftDescs,
      buildingNames,
      buildingDescs,
      buildingShortFx,
      jobNames,
      jobDescs,
      zoneNames,
      zoneHints,
      manualLabels,
      techOverrides
    };
  }

  function getTechDisplay(tech, profile) {
    if (!tech) return { name: '', desc: '', effectTag: '', goalHint: '' };
    const ov = profile && profile.techOverrides && profile.techOverrides[tech.id];
    return {
      name: (ov && ov.name) || tech.name,
      desc: (ov && ov.desc) || tech.desc,
      effectTag: (ov && ov.effectTag) || tech.effectTag,
      goalHint: (ov && ov.goalHint) || tech.goalHint
    };
  }

  function getScoutDisplay(mission, profile) {
    if (!mission) return { name: '', desc: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      name: (isAq && mission.oceanName) || mission.name,
      desc: (isAq && mission.oceanDesc) || mission.desc
    };
  }

  // =========================================================================
  // 9. 核心特质修正引擎：100% 兑现 23 物种 + 9 类群 + 6 地形 + 早期印记
  // =========================================================================
  function computeTraitModifiers(origin) {
    const sp = SHARED.getSpeciesById(origin && origin.speciesId) || SHARED.SPECIES_CATALOG[0];
    const genus = SHARED.getGenusById(sp.genusId) || SHARED.GENERA[0];
    const hab = SHARED.getHabitatById(origin && origin.habitat) || SHARED.HABITAT_OPTIONS[0];
    const imprintIds = Array.isArray(origin && origin.imprints) ? origin.imprints : [];
    const crises = Array.isArray(origin && origin.crisesSurvived) ? origin.crisesSurvived : [];

    const mods = {
      // Production multipliers
      allProdMult: 1.0,
      foodMult: 1.0,
      farmMult: 1.0,
      compostMult: 1.0,
      lumberMult: 1.0,
      quarryMult: 1.0,
      huntMult: 1.0,
      fursMult: 1.0,
      knowledgeMult: 1.0,
      copperMult: 1.0,
      gatherClickMult: 1.0,

      // Crafting multipliers
      craftMult: 1.0,
      toolsCraftMult: 1.0,
      ropeCraftMult: 1.0,
      brickCraftMult: 1.0,

      // Cost & scaling modifiers
      buildCostMult: 1.0,
      stoneBuildCostMult: 1.0,
      techCostMult: 1.0,
      fireSmeltCostMult: 1.0,
      costScaleDelta: 0.0,

      // Storage & population
      capMult: 1.0,
      knowledgeCapMult: 1.0,
      housingCapMult: 1.0,
      popGrowthMult: 1.0,
      foodConsumeMult: 1.0,
      spoilageMult: 1.0,
      queueCapBonus: sp.queueBonus || 0,
      queueSpeedMult: 1.0,

      // Combat, defense, scouting
      guardPowerMult: 1.0,
      raidLossMult: 1.0,
      raidLootMult: 1.0,
      raidWarnMult: 1.0,
      scoutMult: 1.0,
      scoutSpeedMult: 1.0,

      // Morale & environment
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

      // Special booleans / passive hooks
      snowImmune: false,
      winterImmune: false,
      droughtImmune: false,
      rainMoraleImmune: SHARED.isAquaticSpecies(sp.id),
      terrainPenaltyImmune: false,
      idleAutoHunt: false,
      useCompost: false,
      stoneToFoodBonus: false,
      sappyStoneRate: 0.0,

      activeEffectsList: []
    };

    const pushFx = (source, name, desc, tone) => {
      mods.activeEffectsList.push({ source, name, desc, tone });
    };

    // ----- A. 9 类群共性 -----
    switch (genus.id) {
      case 'humanoid':
        mods.craftMult *= 1.12;
        mods.buildCostMult *= 0.94;
        mods.terrainPenaltyImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '打造效率 +12%、建造省 6%，免疫不利地形减产', 'pos');
        break;
      case 'carnivora':
        mods.huntMult *= 1.18;
        mods.scoutMult *= 1.18;
        mods.snowImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '渔猎与探路收益 +18%，风雪天不减速', 'pos');
        break;
      case 'reptilian':
        mods.foodConsumeMult *= 0.82;
        mods.raidLossMult *= 0.85;
        pushFx('类群共性', genus.sharedTrait.name, '族人口粮消耗 -18%，遭袭损失 -15%', 'pos');
        break;
      case 'avian':
        mods.stoneBuildCostMult *= 0.80;
        mods.raidWarnMult *= 2.0;
        pushFx('类群共性', genus.sharedTrait.name, '建筑石料花费 -20%，猛兽袭扰预警时间翻倍', 'pos');
        break;
      case 'insectoid':
        mods.costScaleDelta -= 0.025;
        mods.overcrowdMoralePenaltyMult *= 0.5;
        pushFx('类群共性', genus.sharedTrait.name, '建筑涨价幅度降低，高人口士气损耗减半', 'pos');
        break;
      case 'aquatic_symbiotic':
        mods.huntMult *= 1.25;
        mods.craftMult *= 1.15;
        pushFx('类群共性', genus.sharedTrait.name, '海流捕捞 +25%、手工合成 +15%，水下不受降雨士气惩罚', 'pos');
        break;
      case 'amphibian':
        mods.huntMult *= 1.12;
        mods.gatherClickMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '渔猎 +12%，手动采集 +12%，水陆自如', 'pos');
        break;
      case 'plant':
        mods.foodConsumeMult *= 0.75;
        mods.scoutSpeedMult *= 0.85;
        mods.sappyStoneRate += 0.08;
        pushFx('类群共性', genus.sharedTrait.name, '口粮需求 -25%，根系琥珀微幅产石；探路速度 -15%', 'pos');
        break;
      case 'fungi':
        mods.spoilageMult *= 0.70;
        mods.useCompost = true;
        pushFx('类群共性', genus.sharedTrait.name, '腐木菌床自动分解产粮（无需农民），食物腐败 -30%', 'pos');
        break;
    }

    // ----- B. 23 物种专属（2 正 + 1 负） -----
    switch (sp.id) {
      case 'homo_sapiens':
        mods.techCostMult *= 0.90;
        mods.buildCostMult *= 0.94;
        mods.allProdMult *= 1.08;
        mods.moraleBonus += 4;
        mods.guardPowerMult *= 0.90;
        pushFx('种族优点', '善于创造', '科技花费 -10%，建筑造价 -6%', 'pos');
        pushFx('种族优点', '适应力强', '全产出 +8%，基础士气 +4%', 'pos');
        pushFx('种族短板', '想法太多', '守卫战力 -10%', 'neg');
        break;
      case 'homo_borealis':
        mods.winterPenaltyMult *= 0.50;
        mods.quarryMult *= 1.22;
        mods.huntMult *= 1.22;
        mods.toolsCraftMult *= 1.15;
        mods.foodConsumeMult *= 1.15;
        pushFx('种族优点', '耐寒体格', '冬季减产减半，采石与渔猎 +22%', 'pos');
        pushFx('种族优点', '打磨老手', '石器骨具打造 +15%', 'pos');
        pushFx('种族短板', '饭量大', '全族口粮消耗 +15%', 'neg');
        break;
      case 'lupine':
        mods.huntMult *= 1.25;
        mods.guardPowerMult *= 1.25;
        mods.scoutSpeedMult *= 1.20;
        mods.farmMult *= 0.80;
        mods.idleAutoHunt = true;
        pushFx('种族优点', '狼群围猎', '渔猎与守卫战力 +25%，闲置人口自动出外打猎', 'pos');
        pushFx('种族优点', '长途奔袭', '探路队速度 +20%', 'pos');
        pushFx('种族短板', '只爱吃肉', '农耕类产出 -20%', 'neg');
        break;
      case 'felid':
        mods.nightProdMult *= 1.28;
        mods.huntMult *= 1.15;
        mods.craftMult *= 1.12;
        mods.knowledgeMult *= 1.12;
        mods.lumberMult *= 0.88;
        mods.quarryMult *= 0.88;
        pushFx('种族优点', '夜行伏击', '夜晚全产出 +28%，渔猎 +15%', 'pos');
        pushFx('种族优点', '手巧好奇', '手工打造与知识产出 +12%', 'pos');
        pushFx('种族短板', '不爱苦力', '伐木与采石速度 -12%', 'neg');
        break;
      case 'gecko':
        mods.raidLossMult *= 0.65;
        mods.quarryMult *= 1.14;
        mods.craftMult *= 1.15;
        mods.winterPenaltyMult *= 1.45;
        mods.summerProdBonus += 0.12;
        pushFx('种族优点', '变色伪装', '遭袭资源与人员损失 -35%', 'pos');
        pushFx('种族优点', '飞檐走壁', '采石 +14%，手工效率 +15%', 'pos');
        pushFx('种族短板', '冷血怕冻', '冬季额外减产（夏季炎热反增 +12%）', 'neg');
        break;
      case 'tortoisan':
        mods.raidLossMult *= 0.55;
        mods.capMult *= 1.30;
        mods.knowledgeMult *= 1.15;
        mods.popGrowthMult *= 0.85;
        mods.queueSpeedMult *= 0.85;
        pushFx('种族优点', '厚重龟壳', '遭袭损失 -45%，全仓库上限 +30%', 'pos');
        pushFx('种族优点', '长寿积累', '知识产出 +15%', 'pos');
        pushFx('种族短板', '慢性子', '人口增长与队列执行 -15%', 'neg');
        break;
      case 'corvid':
        mods.knowledgeCapMult *= 1.22;
        mods.spoilageMult *= 0.50;
        mods.craftMult *= 1.14;
        mods.raidLossMult *= 1.18;
        pushFx('种族优点', '爱攒余粮', '知识上限 +22%，粮仓腐败减半', 'pos');
        pushFx('种族优点', '巧嘴造物', '工匠打造效率 +14%', 'pos');
        pushFx('种族短板', '骨头较脆', '遭袭损失 +18%', 'neg');
        break;
      case 'pterosaur':
        mods.huntMult *= 1.25;
        mods.scoutMult *= 1.25;
        mods.allProdMult *= 1.08;
        mods.moraleBonus += 5;
        mods.copperMult *= 0.82;
        mods.quarryMult *= 0.88;
        pushFx('种族优点', '乘风滑翔', '渔猎与探路收获 +25%', 'pos');
        pushFx('种族优点', '高氧肺活量', '全局产出 +8%，士气 +5%', 'pos');
        pushFx('种族短板', '怕钻山洞', '采石 -12%，采铜 -18%', 'neg');
        break;
      case 'antid':
        mods.popGrowthMult *= 1.35;
        mods.quarryMult *= 1.24;
        mods.farmMult *= 1.16;
        mods.buildCostMult *= 0.92;
        mods.techCostMult *= 1.12;
        pushFx('种族优点', '极速繁殖', '人口增长速度 +35%', 'pos');
        pushFx('种族优点', '擅长挖洞', '采石 +24%、产粮 +16%、造价 -8%', 'pos');
        pushFx('种族短板', '按部就班', '科技研究花费 +12%', 'neg');
        break;
      case 'mantis':
        mods.toolsCraftMult *= 1.26;
        mods.huntMult *= 1.26;
        mods.raidLootMult *= 1.30;
        mods.scoutMult *= 1.18;
        mods.housingCapMult *= 0.88;
        pushFx('种族优点', '快刀前肢', '石器打造与渔猎 +26%', 'pos');
        pushFx('种族优点', '以战养战', '击退袭扰战利品 +30%，探路收获 +18%', 'pos');
        pushFx('种族短板', '独来独往', '住房人口上限 -12%（最少保留基础 2 位）', 'neg');
        break;
      case 'octigoran':
        mods.queueCapBonus = Math.max(mods.queueCapBonus, 2);
        mods.craftMult *= 1.22;
        mods.knowledgeMult *= 1.12;
        mods.fireSmeltCostMult *= 1.15;
        pushFx('种族优点', '八腕多开', '建造队列上限 +2（总计 7 格），手工效率 +22%', 'pos');
        pushFx('种族优点', '变色交流', '潮汐记事产出 +12%', 'pos');
        pushFx('种族短板', '离不开水', '水下高温熔炼与热泉加工多花 15%', 'neg');
        break;
      case 'chlorosalamander':
        mods.sunnyFoodConsumeMult *= 0.70;
        mods.raidLossMult *= 0.60;
        mods.cloudyRainProdMult *= 0.85;
        pushFx('种族优点', '晒太阳顶饿', '晴朗天气口粮消耗 -30%', 'pos');
        pushFx('种族优点', '断肢再生', '遭袭人员与物资损失 -40%', 'pos');
        pushFx('种族短板', '怕阴雨天', '阴雨或风雪天产出 -15%', 'neg');
        break;
      case 'teuthid':
        mods.nightProdMult *= 1.15;
        mods.knowledgeMult *= 1.15;
        mods.huntMult *= 1.20;
        mods.guardPowerMult *= 1.20;
        mods.raidLossMult *= 1.20;
        pushFx('种族优点', '发光交流', '暗海夜晚产出 +15%，潮汐记事 +15%', 'pos');
        pushFx('种族优点', '成群结队', '集体捕捞与守礁战力 +20%', 'pos');
        pushFx('种族短板', '身子软', '遭袭损失 +20%', 'neg');
        break;
      case 'carcinid':
        mods.raidLossMult *= 0.65;
        mods.guardPowerMult *= 1.18;
        mods.buildCostMult *= 0.88;
        mods.huntMult *= 1.22;
        mods.scoutSpeedMult *= 0.85;
        pushFx('种族优点', '重甲护身', '遭袭损失 -35%，守礁战力 +18%', 'pos');
        pushFx('种族优点', '潮汐筑巢', '建造省 12%，洋流捕捞 +22%', 'pos');
        pushFx('种族短板', '横着走路', '探路队行进速度 -15%', 'neg');
        break;
      case 'arachnid':
        mods.ropeCraftMult *= 1.25;
        mods.craftMult *= 1.10;
        mods.huntMult *= 1.20;
        mods.winterPenaltyMult *= 1.35;
        pushFx('种族优点', '丝线巧手', '绳网织物效率 +25%，全局手工 +10%', 'pos');
        pushFx('种族优点', '耐心伏击', '陷阱渔猎收获 +20%', 'pos');
        pushFx('种族短板', '怕冷', '冬季减产额外加重', 'neg');
        break;
      case 'cetacean':
        mods.knowledgeMult *= 1.15;
        mods.huntMult *= 1.25;
        mods.scoutMult *= 1.18;
        mods.lumberMult *= 0.76;
        mods.quarryMult *= 0.76;
        pushFx('种族优点', '远距歌声', '潮汐记事产出 +15%', 'pos');
        pushFx('种族优点', '大海为家', '深海捕鱼 +25%，探路收获 +18%', 'pos');
        pushFx('种族短板', '上不了岸', '采藻与采掘礁石效率 -24%', 'neg');
        break;
      case 'laminarian':
        mods.raidLossMult *= 0.70;
        mods.weatherPenaltyMult *= 0.70;
        mods.popGrowthMult *= 1.20;
        mods.scoutSpeedMult *= 0.75;
        pushFx('种族优点', '潮汐感知', '恶劣天气与袭扰损失 -30%', 'pos');
        pushFx('种族优点', '连成一片', '人口增长速度 +20%', 'pos');
        pushFx('种族短板', '扎根海底', '外出探路速度 -25%', 'neg');
        break;
      case 'arborean':
        mods.capMult *= 1.20;
        mods.sappyStoneRate += 0.14;
        mods.knowledgeMult *= 1.18;
        mods.popGrowthMult *= 0.75;
        pushFx('种族优点', '根系连网', '全仓库上限 +20%，根系树液附带稳定石料', 'pos');
        pushFx('种族优点', '活得极久', '知识产出 +18%', 'pos');
        pushFx('种族短板', '长得太慢', '人口增长速度 -25%', 'neg');
        break;
      case 'cactoid':
        mods.droughtFoodConsumeMult *= 0.60;
        mods.raidLossMult *= 0.70;
        mods.rainProdMult *= 0.80;
        pushFx('种族优点', '储水', '干旱天气口粮消耗 -40%', 'pos');
        pushFx('种族优点', '刺甲', '遭袭损失 -30%', 'pos');
        pushFx('种族短板', '怕涝', '降雨与暴雨天产出 -20%', 'neg');
        break;
      case 'dionaean':
        mods.huntMult *= 1.20;
        mods.guardPowerMult *= 1.20;
        mods.foodMult *= 1.15;
        mods.scoutSpeedMult *= 0.70;
        pushFx('种族优点', '电信号', '伏击渔猎与守家战力 +20%', 'pos');
        pushFx('种族优点', '捕食补给', '全食物产出 +15%', 'pos');
        pushFx('种族短板', '扎根不动', '外出探路速度 -30%', 'neg');
        break;
      case 'lichenoid':
        mods.winterImmune = true;
        mods.droughtImmune = true;
        mods.quarryMult *= 1.20;
        mods.stoneToFoodBonus = true;
        mods.popGrowthMult *= 0.70;
        pushFx('种族优点', '耐寒耐旱', '冬季与干旱完全不减产', 'pos');
        pushFx('种族优点', '溶石成土', '采石 +20%，石工顺带化岩肥土产粮', 'pos');
        pushFx('种族短板', '长得极慢', '人口增长速度 -30%', 'neg');
        break;
      case 'mycelial':
        mods.knowledgeMult *= 1.15;
        mods.allProdMult *= 1.06;
        mods.spoilageMult *= 0.70;
        mods.compostMult *= 1.25;
        mods.sunnyDayProdMult *= 0.80;
        pushFx('种族优点', '全身相连', '知识 +15%，全局协作 +6%', 'pos');
        pushFx('种族优点', '分解万物', '堆肥产粮 +25%，腐败额外 -30%', 'pos');
        pushFx('种族短板', '见不得光', '晴朗白昼产出 -20%（阴雨与夜间正常）', 'neg');
        break;
      case 'agaric':
        mods.popGrowthMult *= 1.30;
        mods.scoutSpeedMult *= 1.15;
        mods.compostMult *= 1.18;
        mods.foodMult *= 1.15;
        mods.knowledgeMult *= 0.85;
        pushFx('种族优点', '孢子云', '人口增长 +30%，探路扩张 +15%', 'pos');
        pushFx('种族优点', '分解一切', '堆肥 +18%，食物总产 +15%', 'pos');
        pushFx('种族短板', '不耐久', '知识积累 -15%', 'neg');
        break;
    }

    // ----- C. 6 大初始地形 -----
    const applyHabPenalty = !mods.terrainPenaltyImmune;
    const isAq = SHARED.isAquaticSpecies(sp.id);
    switch (hab.id) {
      case 'valley':
        mods.farmMult *= 1.20;
        mods.buildCostMult *= 0.96;
        pushFx('落脚地形', hab.name, isAq ? '藻贝与食源产出 +20%，营建造价 -4%' : '农田与食源产出 +20%，建村造价 -4%', 'env');
        break;
      case 'coastal':
        mods.huntMult *= 1.12;
        mods.copperMult *= 1.10;
        if (applyHabPenalty) mods.fursMult *= 0.95;
        pushFx('落脚地形', hab.name, `捕捞 +12%、沿岸矿石 +10%${applyHabPenalty ? (isAq ? '；海兽韧皮 -5%' : '；毛皮 -5%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'highland':
        mods.copperMult *= 1.18;
        mods.quarryMult *= 1.12;
        if (applyHabPenalty) mods.farmMult *= 0.90;
        pushFx('落脚地形', hab.name, `${isAq ? '热泉铜矿 +18%、采礁 +12%' : '铜矿 +18%、采石 +12%'}${applyHabPenalty ? (isAq ? '；藻贝 -10%' : '；农产 -10%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'savanna':
        mods.huntMult *= 1.18;
        mods.farmMult *= 1.10;
        if (applyHabPenalty) mods.lumberMult *= 0.80;
        pushFx('落脚地形', hab.name, `${isAq ? '捕捞 +18%、藻贝 +10%' : '狩猎 +18%、农产 +10%'}${applyHabPenalty ? (isAq ? '；采藻 -20%' : '；伐木 -20%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'taiga':
        mods.popGrowthMult *= 1.25;
        mods.lumberMult *= 1.12;
        mods.winterExtraCold = applyHabPenalty;
        pushFx('落脚地形', hab.name, isAq ? '人口增长 +25%、采藻 +12%（寒流更长）' : '人口增长 +25%、伐木 +12%（寒季更长）', 'env');
        break;
      case 'desert':
        mods.quarryMult *= 1.20;
        mods.droughtChanceBonus += 0.25;
        if (applyHabPenalty) mods.lumberMult *= 0.75;
        if (sp.id === 'octigoran') mods.buildCostMult *= 1.08;
        pushFx('落脚地形', hab.name, `${isAq ? '采礁 +20%' : '采石 +20%'}${applyHabPenalty ? (isAq ? '；藻林稀疏 -25%' : '；树少伐木 -25%') : '（双手灵巧免疫减益）'}，${isAq ? '偶发贫营养期' : '偶发干旱'}`, 'env');
        break;
    }

    // ----- D. 史前早期印记（4 项） -----
    if (imprintIds.includes('fluid_membrane')) {
      mods.allProdMult *= 1.08;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '柔软薄皮', '全局采集产出 +8%，手动采集 +12%', 'pos');
    }
    if (imprintIds.includes('silicate_wall')) {
      mods.capMult *= 1.15;
      mods.raidLossMult *= 0.85;
      pushFx('史前印记', '坚硬外壳', '全仓库上限 +15%，遭袭损失 -15%', 'pos');
    }
    if (imprintIds.includes('chemosynthesis')) {
      mods.winterImmune = true;
      mods.quarryMult *= 1.08;
      mods.copperMult *= 1.10;
      pushFx('史前印记', '化能合成', '冬季严寒不减产，采石 +8%、铜矿 +10%', 'pos');
    }
    if (imprintIds.includes('heterotrophy')) {
      mods.huntMult *= 1.15;
      mods.scoutMult *= 1.15;
      mods.gatherClickMult *= 1.15;
      pushFx('史前印记', '异养吞食', '渔猎与探路收益 +15%，手动采集 +15%', 'pos');
    }

    // ----- E. 史前渡劫韧性 -----
    if (crises.length > 0) {
      const mBonus = Math.min(6, crises.length * 2);
      mods.moraleBonus += mBonus;
      pushFx('史前历练', `熬过 ${crises.length} 场大危机`, `远古血脉的坚韧：基础士气 +${mBonus}%`, 'env');
    }

    return mods;
  }

  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));
  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));

  function isZoneUnlocked(zoneId, state) {
    if (!zoneId || zoneId === 'overview') return true;
    if (zoneId === 'hearth' || zoneId === 'forest') return true;
    const rule = ZONE_UNLOCK_RULES[zoneId];
    if (!rule) return false;
    if (!rule.techId) return true;
    return !!(state && state.techs && state.techs[rule.techId]);
  }

  function getZoneDisplayName(zoneId, state, profile) {
    const isAq = !!(profile && profile.isAquatic);
    if (zoneId === 'hearth') {
      const hasFire = !!(state && state.techs && state.techs.fire);
      if (!hasFire) return isAq ? '浅礁营地' : '初始营地';
    }
    return (profile && profile.zoneNames && profile.zoneNames[zoneId])
      || (ZONE_BY_ID[zoneId] && ZONE_BY_ID[zoneId].defaultName)
      || zoneId;
  }

  function getZoneUnlockInfo(zoneId, profile) {
    const rule = ZONE_UNLOCK_RULES[zoneId] || {
      techId: null,
      wildLabel: '未探索荒野',
      oceanWildLabel: '未探索水域',
      wildHint: '尚未开辟的原始荒野',
      oceanWildHint: '尚未开辟的原始海底'
    };
    const isAq = !!(profile && profile.isAquatic);
    const tech = rule.techId ? TECH_BY_ID[rule.techId] : null;
    const reqTechName = tech ? getTechDisplay(tech, profile).name : '';
    const zoneName = (profile && profile.zoneNames && profile.zoneNames[zoneId])
      || (ZONE_BY_ID[zoneId] && ZONE_BY_ID[zoneId].defaultName)
      || zoneId;
    const shortAreaMap = {
      farm: isAq ? '藻贝田' : (profile && profile.isFungi ? '菌床' : (profile && profile.isCarnivore ? '狩猎营' : '农田')),
      river: isAq ? '海沟猎场' : '河岸猎场',
      quarry: isAq ? '火山岩矿崖' : '矿崖石场'
    };
    const unlockTarget = shortAreaMap[zoneId] || zoneName;
    return {
      zoneId,
      requiredTechId: rule.techId || null,
      requiredTechName: reqTechName,
      zoneName,
      wildLabel: isAq ? rule.oceanWildLabel : rule.wildLabel,
      wildHint: isAq ? rule.oceanWildHint : rule.wildHint,
      unlockHint: reqTechName ? `研究「${reqTechName}」后可开辟${unlockTarget}` : '',
      lockedToast: reqTechName ? `尚未开辟「${zoneName}」：请先研究「${reqTechName}」` : ''
    };
  }

  window.STARFIRE_STONE_DATA = {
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
    TECHS,
    TECH_BY_ID,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    DAY_CYCLE_SECONDS,
    SEASONS,
    WEATHERS,
    SCOUT_MISSIONS,
    RAID_TEMPLATES,
    getTribeProfile,
    getTechDisplay,
    getScoutDisplay,
    computeTraitModifiers,
    isZoneUnlocked,
    getZoneDisplayName,
    getZoneUnlockInfo
  };
})();
