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
    { id: 'food',      defaultName: '食物', color: '#15803d', barCls: 'bg-emerald-600', textCls: 'text-emerald-800', baseCap: 160, initialUnlocked: true },
    { id: 'lumber',    defaultName: '木材', color: '#92400e', barCls: 'bg-amber-700',   textCls: 'text-amber-900',   baseCap: 130, initialUnlocked: true },
    { id: 'stone',     defaultName: '石料', color: '#57534e', barCls: 'bg-stone-600',   textCls: 'text-stone-700',   baseCap: 110, initialUnlocked: false },
    { id: 'furs',      defaultName: '毛皮', color: '#b45309', barCls: 'bg-orange-600',  textCls: 'text-orange-800',  baseCap: 80,  initialUnlocked: false },
    { id: 'knowledge', defaultName: '知识', color: '#0f766e', barCls: 'bg-teal-600',    textCls: 'text-teal-800',    baseCap: 75,  initialUnlocked: false },
    { id: 'copper',    defaultName: '铜矿', color: '#0e7490', barCls: 'bg-cyan-700',    textCls: 'text-cyan-800',    baseCap: 70,  initialUnlocked: false }
  ];

  const CRAFT_RESOURCES = [
    {
      id: 'tools', defaultName: '石器骨具', textCls: 'text-amber-900',
      unlockTech: 'workshop_tech',
      recipe: { lumber: 18, stone: 22 },
      desc: '磨制石斧、骨针与木柄工具，用于工坊、灌溉与采矿建设。'
    },
    {
      id: 'rope', defaultName: '绳网织物', textCls: 'text-orange-900',
      unlockTech: 'cordage',
      recipe: { lumber: 14, furs: 14 },
      desc: '坚韧草绳、渔网与皮带，用于渔猎营、哨塔与高级工程。'
    },
    {
      id: 'brick', defaultName: '陶砖石坯', textCls: 'text-rose-900',
      unlockTech: 'pottery',
      recipe: { stone: 34, lumber: 14 },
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
    {
      id: 'crafter',    defaultName: '工匠',     uncapped: false, unlockTech: 'workshop_tech',
      capBuilding: 'workshop', capPerBld: 1,
      capBuildings: [{ id: 'workshop', per: 1 }, { id: 'weaver', per: 1 }],
      desc: '在工坊与织作坊自动把原材料打造成石器、绳网或陶砖。'
    },
    { id: 'scholar',    defaultName: '学者',     uncapped: false, unlockTech: 'oral_tradition',  capBuilding: 'elder_circle', capPerBld: 1, desc: '在长老火塘整理历法与经验，稳定产出知识。' },
    { id: 'guard',      defaultName: '守卫',     uncapped: false, unlockTech: 'watchtower_tech', capBuilding: 'palisade',     capPerBld: 2, desc: '巡逻防备猛兽袭扰，平时顺带捕猎并执行探路任务。' }
  ];

  // =========================================================================
  // 4. 建筑（18 项，横跨石器 4 幕）
  // =========================================================================
  const BUILDINGS = [
    {
      id: 'housing', phase: 1, zone: 'hearth', defaultName: '简易窝棚',
      unlockTech: 'shelter', baseCost: { lumber: 24, stone: 12 }, costScale: 1.25,
      desc: '遮风挡雨的居所，每座提供 +2 人口上限。',
      effectShort: '+2 人口上限'
    },
    {
      id: 'longhouse', phase: 3, zone: 'hearth', defaultName: '木石长屋',
      unlockTech: 'longhouse_tech', baseCost: { lumber: 120, stone: 110, tools: 4, rope: 4 }, costScale: 1.28,
      desc: '以粗木梁柱与石基垒砌的多室大屋，每座提供 +5 人口上限、+2% 部落士气，并缓解高人口拥挤压力。',
      effectShort: '+5 人口上限 · 士气 +2%'
    },
    {
      id: 'farm', phase: 1, zone: 'farm', defaultName: '开垦农田',
      unlockTech: 'farming', baseCost: { lumber: 22, food: 18 }, costScale: 1.30,
      desc: '平整肥沃土地，每块提升农民产出 +12% 并提供微量基础收成。',
      effectShort: '农产 +12% · +0.15 食物/秒'
    },
    {
      id: 'pasture', phase: 3, zone: 'river', defaultName: '驯化畜栏',
      unlockTech: 'animal_taming', baseCost: { lumber: 95, food: 80, rope: 4 }, costScale: 1.34,
      desc: '围栏圈养驯化草食兽群，稳定提供肉乳与毛皮，每座额外 +100 食物上限。',
      effectShort: '+0.45 食物/s · +0.40 毛皮/s · 食限 +100'
    },
    {
      id: 'lumber_camp', phase: 1, zone: 'forest', defaultName: '伐木营地',
      unlockTech: 'stone_axe', baseCost: { lumber: 30, stone: 18 }, costScale: 1.32,
      desc: '集中堆放原木与磨斧，每座 +10% 伐木效率、+55 木材上限。',
      effectShort: '木材 +10% · 上限 +55'
    },
    {
      id: 'quarry_pit', phase: 1, zone: 'quarry', defaultName: '采石坑',
      unlockTech: 'quarrying', baseCost: { lumber: 32, stone: 22 }, costScale: 1.32,
      desc: '开凿岩层取石，每座 +10% 采石效率、+55 石料上限。',
      effectShort: '石料 +10% · 上限 +55'
    },
    {
      id: 'shed', phase: 2, zone: 'hearth', defaultName: '储物棚',
      unlockTech: 'storage', baseCost: { lumber: 46, stone: 34 }, costScale: 1.30,
      desc: '防潮避雨的公用仓棚，大幅提高木材、石料、毛皮与铜矿上限。',
      effectShort: '木/石 +100 · 皮 +60 · 铜 +50 上限'
    },
    {
      id: 'granary', phase: 2, zone: 'farm', defaultName: '架空粮仓',
      unlockTech: 'storage', baseCost: { lumber: 42, stone: 28 }, costScale: 1.30,
      desc: '干爽防鼠的储粮仓，每座 +240 食物上限，首座使食物腐败减半。',
      effectShort: '食物上限 +240 · 腐败大幅降低'
    },
    {
      id: 'hunting_camp', phase: 2, zone: 'river', defaultName: '渔猎营棚',
      unlockTech: 'cordage', baseCost: { lumber: 52, stone: 24, furs: 10 }, costScale: 1.32,
      desc: '河岸林边的捕捞狩猎据点，每座 +2 渔猎手岗位、+10% 渔猎收获、+25 毛皮上限。',
      effectShort: '+2 渔猎手 · 渔猎 +10%'
    },
    {
      id: 'workshop', phase: 2, zone: 'hearth', defaultName: '石器工坊',
      unlockTech: 'workshop_tech', baseCost: { lumber: 56, stone: 52, tools: 2 }, costScale: 1.30,
      desc: '集中打制器物的作坊，每座 +1 工匠岗位、+10% 自动打造速度。',
      effectShort: '+1 工匠 · 打造速度 +10%'
    },
    {
      id: 'weaver', phase: 3, zone: 'hearth', defaultName: '织布坊',
      unlockTech: 'weaving', baseCost: { lumber: 90, furs: 40, rope: 5 }, costScale: 1.33,
      desc: '架设木框织机纺线织布，每座 +1 工匠岗位、绳网转化 +4%（最高 +12%）、士气 +2%。',
      effectShort: '+1 工匠 · 绳网 +4% · 士气 +2%'
    },
    {
      id: 'irrigation', phase: 3, zone: 'farm', defaultName: '灌溉水渠',
      unlockTech: 'irrigation_tech', baseCost: { stone: 85, lumber: 55, tools: 4 }, costScale: 1.34,
      desc: '引水入田，每条水渠令农田/菌床/猎营产出 +18%，减轻干旱损失。',
      effectShort: '食源产出 +18% · 抗旱'
    },
    {
      id: 'elder_circle', phase: 2, zone: 'hearth', defaultName: '长老火塘',
      unlockTech: 'oral_tradition', baseCost: { lumber: 65, stone: 70, rope: 3 }, costScale: 1.30,
      desc: '族人夜话与刻石记事之地，每座 +1 学者岗位、+100 知识上限。',
      effectShort: '+1 学者 · 知识上限 +100'
    },
    {
      id: 'market', phase: 3, zone: 'hearth', defaultName: '易物市集',
      unlockTech: 'barter_post', baseCost: { lumber: 130, stone: 120, brick: 5, rope: 6 }, costScale: 1.35,
      desc: '氏族互通有无的交换场地，解锁「以物易物」调剂余缺，每座提升兑换比率并 +2% 全局产出（最高 +8%）。',
      effectShort: '解锁以物易物 · 全局 +2%'
    },
    {
      id: 'palisade', phase: 3, zone: 'river', defaultName: '木栅哨塔',
      unlockTech: 'watchtower_tech', baseCost: { lumber: 78, stone: 54, rope: 4 }, costScale: 1.36,
      desc: '加固营地外围并设高台望哨，每座 +2 守卫岗位、+25% 袭扰防御。',
      effectShort: '+2 守卫 · 守家 +25%'
    },
    {
      id: 'totem', phase: 3, zone: 'hearth', defaultName: '图腾广场',
      unlockTech: 'totem_rite', baseCost: { stone: 130, lumber: 95, brick: 5, furs: 42 }, costScale: 1.38,
      desc: '树立族群图腾与议事石台，每座 +6% 士气、+2% 士气上限。',
      effectShort: '士气 +6% · 士气上限 +2%'
    },
    {
      id: 'copper_mine', phase: 4, zone: 'quarry', defaultName: '露天铜矿井',
      unlockTech: 'prospecting', baseCost: { lumber: 135, stone: 165, tools: 8, rope: 6 }, costScale: 1.38,
      desc: '顺着孔雀石矿脉开掘，每座自动产出 +0.90 铜矿/秒，+55 铜矿上限。',
      effectShort: '+0.90 铜矿/秒 · 铜上限 +55'
    },
    {
      id: 'kiln', phase: 4, zone: 'hearth', defaultName: '高温陶窑',
      unlockTech: 'bronze_smelt', baseCost: { stone: 460, brick: 22, copper: 200, tools: 16 }, costScale: 1.42,
      fireRelated: true,
      desc: '鼓风提温的耐火大窑，每座提升铜矿产出 +15%、陶砖转化 +6%（最高 +12%），也是开启青铜曙光的必备设施！',
      effectShort: '铜产 +15% · 陶砖 +6% · 收官必备'
    }
  ];

  // =========================================================================
  // 5. 石器科技树（48 项，横跨 4 幕，校准首轮 35–48 分钟通关节奏）
  // =========================================================================
  const ACT_META = {
    land: [
      { tier: 1, title: '第一幕 · 旧石器求生', subtitle: '打石生火、骨雕草药、搭棚立晷' },
      { tier: 2, title: '第二幕 · 中石器精进', subtitle: '农耕定居、榫卯越冬、观星与工坊' },
      { tier: 3, title: '第三幕 · 新石器繁盛', subtitle: '长屋蓄牧、鞣革记账、号角与祭典' },
      { tier: 4, title: '第四幕 · 红铜与巨石奇观', subtitle: '淘矿滑道、筑起四阶奇观、迎来青铜曙光' }
    ],
    ocean: [
      { tier: 1, title: '第一幕 · 深海旧石器求生', subtitle: '磨刃引泉、贝雕药藻、营建礁穴' },
      { tier: 2, title: '第二幕 · 浅礁中石器精进', subtitle: '藻贝养殖、礁榫冷窟、月潮与礁坊' },
      { tier: 3, title: '第三幕 · 珊瑚新石器繁盛', subtitle: '珊瑚大穴、酶革贝筹、声讯与易货' },
      { tier: 4, title: '第四幕 · 热泉红铜与巨碑奇观', subtitle: '涡流选矿、浮囊巨碑、点亮青铜曙光' }
    ]
  };

  const TECHS = [
    // ----- 第一幕 · 旧石器求生（9 项） -----
    {
      id: 'club', tier: 1, name: '打制木棍',
      prereqs: [], cost: { lumber: 10 },
      desc: '削尖树枝与硬木作为趁手工具，提高采集效率并能驱赶小兽。',
      effectTag: '手动采食/采木 +50% · 开辟河岸猎场',
      goalHint: '攒 10 木材研究「打制木棍」'
    },
    {
      id: 'flint_knap', tier: 1, name: '压制打石',
      prereqs: ['club'], cost: { food: 18, lumber: 20 },
      desc: '用硬石反复压剥燧石边缘，敲出规整锋利的薄石片。',
      effectTag: '全手动采集 +25% · 采石产出 +10%',
      goalHint: '研究「压制打石」打磨锋利石片'
    },
    {
      id: 'bone_tools', tier: 1, name: '骨石工具',
      prereqs: ['flint_knap'], cost: { food: 26, lumber: 30 },
      desc: '把兽骨与燧石片绑成凿具与刮刀，开始稳定开采石料。',
      effectTag: '解锁石料采集 · 开辟矿崖石场',
      goalHint: '研究「骨石工具」解锁石料并开辟矿崖'
    },
    {
      id: 'bone_carving', tier: 1, name: '骨角精雕',
      prereqs: ['bone_tools'], cost: { food: 40, lumber: 44, stone: 28 },
      desc: '用锋利燧石细雕兽骨鱼钩、骨针与记事刻符，渔猎更精准且鼓舞族心。',
      effectTag: '手动狩猎 +25% · 基础士气 +2%',
      goalHint: '研究「骨角精雕」强化狩猎与士气'
    },
    {
      id: 'fire', tier: 1, name: '生火取暖',
      prereqs: ['bone_tools'], cost: { lumber: 46, stone: 32 },
      fireRelated: true,
      desc: '留住火种烤熟食物、抵御寒冬霜雪，大幅提升营地士气并省下口粮。',
      effectTag: '士气 +8% · 口粮消耗 -12% · 寒冬保暖',
      goalHint: '研究「生火取暖」点亮部落篝火'
    },
    {
      id: 'shelter', tier: 1, name: '搭建住所',
      prereqs: ['bone_tools'], cost: { lumber: 48, stone: 36 },
      desc: '用木杆、树皮与石块搭起遮风避雨的棚屋，真正聚族而居。',
      effectTag: '解锁窝棚、人口增长与岗位分工',
      goalHint: '研究「搭建住所」迎来首批族人'
    },
    {
      id: 'basketry', tier: 1, name: '编篓储食',
      prereqs: ['shelter'], cost: { food: 58, lumber: 66, stone: 42 },
      desc: '用韧条编成轻便背篓与储筐，一次能带回更多收获并扩容营地堆场。',
      effectTag: '食/木/石上限 +35 · 手动食/木 +25%',
      goalHint: '研究「编篓储食」扩大储量并提速采集'
    },
    {
      id: 'herbalism', tier: 1, name: '草药辨识',
      prereqs: ['shelter', 'basketry'], cost: { food: 62, lumber: 52, stone: 32 },
      desc: '辨识止血退热草药与可食根茎，守护族人康健、加快繁衍并减轻伤损。',
      effectTag: '人口增长 +15% · 袭扰损失 -15%',
      goalHint: '研究「草药辨识」守护部落康健'
    },
    {
      id: 'sundial', tier: 1, name: '巨石日晷',
      prereqs: ['fire', 'shelter'], cost: { lumber: 74, stone: 78 },
      desc: '立石观影、记录寒暑与节气，开启知识积累与四季历法。',
      effectTag: '解锁「知识」与历法 · 基础 +0.35 知识/秒',
      goalHint: '研究「巨石日晷」开启知识与四季'
    },

    // ----- 第二幕 · 中石器精进（13 项） -----
    {
      id: 'farming', tier: 2, name: '原始农耕',
      prereqs: ['shelter', 'basketry'], cost: { food: 54, lumber: 66, stone: 42 },
      desc: '留种播撒、堆肥育菌或熏肉囤粮，让食物来源不再全凭运气。',
      effectTag: '开辟农田沃土 · 解锁农田与食物岗位',
      goalHint: '研究「原始农耕」稳住部落粮食'
    },
    {
      id: 'stone_axe', tier: 2, name: '磨制石斧',
      prereqs: ['shelter'], cost: { lumber: 58, stone: 54 },
      desc: '绑紧磨光石斧，放倒粗壮大树的效率成倍提高。',
      effectTag: '解锁伐木营与伐木工岗位 · 可伐古林巨木',
      goalHint: '研究「磨制石斧」自动产木'
    },
    {
      id: 'quarrying', tier: 2, name: '开山采石',
      prereqs: ['shelter', 'flint_knap'], cost: { lumber: 62, stone: 64 },
      desc: '用木楔与石锤沿石缝撬裂岩壁，稳定获取优质建材。',
      effectTag: '解锁采石坑与石工岗位',
      goalHint: '研究「开山采石」稳定产石'
    },
    {
      id: 'bow_spear', tier: 2, name: '复合投矛与弓箭',
      prereqs: ['club', 'sundial'], cost: { lumber: 90, stone: 78, knowledge: 32 },
      desc: '用韧木与兽筋制成远射投矛与长弓，捕猎更准、守卫也更有威慑力。',
      effectTag: '渔猎产出 +20% · 守卫防卫战力 +25%',
      goalHint: '研究「复合投矛与弓箭」强化渔猎与防卫'
    },
    {
      id: 'storage', tier: 2, name: '仓储棚屋',
      prereqs: ['sundial', 'farming'], cost: { lumber: 98, stone: 86, knowledge: 28 },
      desc: '搭起防潮储物棚与架空粮仓，把丰收余粮留到寒冬。',
      effectTag: '解锁储物棚与粮仓（防腐败、破上限必备）',
      goalHint: '研究「仓储棚屋」扩大库容并建粮仓'
    },
    {
      id: 'cordage', tier: 2, name: '编绳织网',
      prereqs: ['sundial'], cost: { food: 80, lumber: 90, knowledge: 24 },
      desc: '搓草皮韧丝为绳，织成捕鱼猎兽的大网并剥制实用毛皮。',
      effectTag: '解锁毛皮、绳网织物、渔猎营与渔猎手',
      goalHint: '研究「编绳织网」解锁毛皮与渔猎'
    },
    {
      id: 'wood_joinery', tier: 2, name: '榫卯绑扎',
      prereqs: ['stone_axe', 'cordage'], cost: { lumber: 150, stone: 115, furs: 36, knowledge: 68 },
      desc: '以藤索与初阶榫槽咬合木石构件，棚屋更稳固省料，工坊器作更顺手。',
      effectTag: '建筑造价 -4% · 自动工匠速度 +12%',
      goalHint: '研究「榫卯绑扎」省料建村并提速工坊'
    },
    {
      id: 'oral_tradition', tier: 2, name: '口述传承',
      prereqs: ['sundial', 'storage'], cost: { food: 140, lumber: 130, stone: 100, knowledge: 55 },
      desc: '围坐火塘传授历法、草药与手艺，确立部落生存传统，让族群经验代代相传。',
      effectTag: '解锁长老火塘、学者与第一部落理念分岔 · 知识 +15%',
      goalHint: '研究「口述传承」培养专职学者并抉择部落传统'
    },
    {
      id: 'star_lore', tier: 2, name: '观星辨季',
      prereqs: ['oral_tradition'], cost: { food: 155, stone: 140, knowledge: 92 },
      desc: '仰观北斗与四季星象流转，提前预判节气更迭与风雪旱涝。',
      effectTag: '学者知识 +15% · 恶劣天气减产减轻 25%',
      goalHint: '研究「观星辨季」提速知识并减轻恶劣天气损耗'
    },
    {
      id: 'drying_smoke', tier: 2, name: '晾晒烟熏',
      prereqs: ['fire', 'storage'], cost: { food: 175, lumber: 135, knowledge: 65 },
      desc: '将谷物日晒风干、肉食架火烟熏，大幅减缓仓内食物腐败。',
      effectTag: '食物腐败 -35% · 通风护粮时长 +50%',
      goalHint: '研究「晾晒烟熏」减少余粮腐败'
    },
    {
      id: 'seasonal_cellar', tier: 2, name: '地窖越冬',
      prereqs: ['drying_smoke'], cost: { food: 185, lumber: 130, stone: 120, knowledge: 78 },
      desc: '挖设恒温深窖并在秋末集中储藏干果肉干，从容度过漫长霜雪寒冬。',
      effectTag: '冬季农产减幅减半 · 粮仓容积额外 +15%',
      goalHint: '研究「地窖越冬」稳度霜雪寒冬'
    },
    {
      id: 'workshop_tech', tier: 2, name: '部落工坊',
      prereqs: ['quarrying', 'cordage'], cost: { lumber: 165, stone: 150, knowledge: 72 },
      desc: '由巧手族人专门打磨骨石器与绳网，告别全靠临时拼凑。',
      effectTag: '解锁石器骨具、石器工坊与工匠岗位',
      goalHint: '研究「部落工坊」开启石器打造与自动工匠'
    },
    {
      id: 'polished_stone', tier: 2, name: '磨制石器',
      prereqs: ['workshop_tech'], cost: { lumber: 220, stone: 210, knowledge: 110, tools: 4 },
      desc: '在砂石水槽里细磨刃面并钻孔安柄，工具更锋利耐用。',
      effectTag: '石器转化 +10% · 木材与石料产出 +15%',
      goalHint: '研究「磨制石器」全面提速伐木与采石'
    },

    // ----- 第三幕 · 新石器繁盛（14 项） -----
    {
      id: 'watchtower_tech', tier: 3, name: '哨戒守卫',
      prereqs: ['bow_spear', 'workshop_tech'], cost: { lumber: 195, stone: 185, knowledge: 125, tools: 4, rope: 4 },
      desc: '在河岸与林缘立起木栅瞭望台，轮班守望并派出探路小队。',
      effectTag: '解锁木栅哨塔、守卫岗位与探路队',
      goalHint: '研究「哨戒守卫」建立防线与探路队'
    },
    {
      id: 'animal_taming', tier: 3, name: '驯化家畜',
      prereqs: ['farming', 'cordage'], cost: { food: 245, lumber: 195, furs: 58, knowledge: 140, rope: 5 },
      desc: '把幼兽引入围栏喂养繁育，不必每次冒险外出也能稳定收肉取皮。',
      effectTag: '解锁驯化畜栏（自动产食物/毛皮 + 食限）',
      goalHint: '研究「驯化家畜」建造驯化畜栏'
    },
    {
      id: 'irrigation_tech', tier: 3, name: '引水灌溉',
      prereqs: ['farming', 'polished_stone'], cost: { lumber: 220, stone: 240, knowledge: 160, tools: 6 },
      desc: '挖渠引流河水润泽农田，旱季也能保住满满粮仓。',
      effectTag: '解锁灌溉水渠（农产 +18% 且抗旱）',
      goalHint: '研究「引水灌溉」大幅提高产粮'
    },
    {
      id: 'weaving', tier: 3, name: '原始织布',
      prereqs: ['cordage', 'workshop_tech'], cost: { lumber: 210, furs: 86, knowledge: 170, rope: 6 },
      desc: '用纺锤与简易木架将纤维与兽毛织成厚实布帛，御寒又耐用。',
      effectTag: '解锁织布坊 · 绳网转化 +10% · 寒季保暖士气 +5%',
      goalHint: '研究「原始织布」建造织布坊扩充工匠'
    },
    {
      id: 'tanning_craft', tier: 3, name: '硝皮鞣制',
      prereqs: ['animal_taming', 'weaving'], cost: { food: 240, furs: 92, knowledge: 205, rope: 7 },
      desc: '以草木单宁与油脂反复鞣制兽皮，成皮柔韧耐磨，防寒护体两全。',
      effectTag: '毛皮产出 +22% · 守卫防卫战力 +15%',
      goalHint: '研究「硝皮鞣制」增产毛皮并加固防卫'
    },
    {
      id: 'longhouse_tech', tier: 3, name: '木石长屋',
      prereqs: ['polished_stone', 'storage'], cost: { lumber: 260, stone: 250, knowledge: 195, tools: 7, rope: 5 },
      desc: '以夯土石基与长木梁柱营建大型聚居长屋，容纳成倍族人安居。',
      effectTag: '解锁二阶住房「木石长屋」（每座 +5 人口）',
      goalHint: '研究「木石长屋」大幅扩充部落人口'
    },
    {
      id: 'pottery', tier: 3, name: '制陶烧砖',
      prereqs: ['fire', 'workshop_tech', 'storage'], cost: { stone: 275, lumber: 255, knowledge: 225, tools: 8 },
      fireRelated: true,
      desc: '捏泥入火烧成陶罐与硬砖，储物更稳，也能承受更高窑温。',
      effectTag: '解锁陶砖石坯 · 全基础资源上限 +18%',
      goalHint: '研究「制陶烧砖」解锁陶砖并提升全库容'
    },
    {
      id: 'reinforced_storage', tier: 3, name: '加固仓棚',
      prereqs: ['pottery', 'longhouse_tech'], cost: { lumber: 330, stone: 340, knowledge: 265, brick: 6, tools: 8 },
      desc: '用石砖砌底、大梁加撑改造全部仓库，库容瞬间大增。',
      effectTag: '储物棚与粮仓的库容加成提升至 1.50 倍',
      goalHint: '研究「加固仓棚」为后期大工程备足库容'
    },
    {
      id: 'barter_post', tier: 3, name: '以物易物市集',
      prereqs: ['oral_tradition', 'weaving'], cost: { food: 360, lumber: 295, furs: 115, knowledge: 285, rope: 7 },
      desc: '在营地要道划定定期易物集市，拿富余物资换取紧缺材料。',
      effectTag: '解锁易物市集与「以物易物」资源调剂',
      goalHint: '研究「以物易物市集」互通余缺'
    },
    {
      id: 'calendar_art', tier: 3, name: '岩画与星历',
      prereqs: ['oral_tradition', 'pottery'], cost: { stone: 350, knowledge: 315, brick: 8, tools: 8 },
      desc: '以矿物颜料在石壁绘制星图与耕作纪事，让知识积累更深远。',
      effectTag: '知识上限 +20% · 学者产出 +20%',
      goalHint: '研究「岩画与星历」大幅提升知识上限与效率'
    },
    {
      id: 'trade_tallies', tier: 3, name: '契木记账',
      prereqs: ['barter_post', 'calendar_art'], cost: { lumber: 310, stone: 280, knowledge: 345, rope: 8, brick: 6 },
      desc: '在刻符筹木与泥板上记录氏族交易与存粮往来，易物更公允且统筹井然。',
      effectTag: '易物兑换率 +10%（防套利封顶） · 建造队列上限 +1',
      goalHint: '研究「契木记账」优化易物并扩充队列'
    },
    {
      id: 'totem_rite', tier: 3, name: '图腾祭典',
      prereqs: ['oral_tradition', 'watchtower_tech'], cost: { food: 410, furs: 135, knowledge: 370, brick: 9, rope: 8 },
      desc: '竖立氏族图腾、举办丰收祭典并定立部落精神风尚，凝聚全族人心。',
      effectTag: '解锁图腾广场、丰收祭典与第二部落理念分岔',
      goalHint: '研究「图腾祭典」修建图腾广场并定立部落精神'
    },
    {
      id: 'drum_signals', tier: 3, name: '号角传讯',
      prereqs: ['watchtower_tech', 'totem_rite'], cost: { lumber: 290, furs: 110, knowledge: 355, rope: 9 },
      desc: '以兽角与皮鼓在各哨塔间传递讯号，探路队协同提速且预警大增。',
      effectTag: '探路速度 +25% · 探路收获 +18% · 袭扰预警 +30%',
      goalHint: '研究「号角传讯」强化探路与哨戒预警'
    },
    {
      id: 'heavy_plow', tier: 3, name: '石犁深耕',
      prereqs: ['irrigation_tech', 'animal_taming'], cost: { food: 465, lumber: 360, stone: 380, knowledge: 410, tools: 10 },
      desc: '以驯化牲畜牵引沉重石犁深翻沃土，亩产再上一个台阶。',
      effectTag: '农田/堆肥/熏肉产出 +20% · 手动收割 +30%',
      goalHint: '研究「石犁深耕」确保大部落口粮充沛'
    },

    // ----- 第四幕 · 红铜与巨石奇观（12 项） -----
    {
      id: 'prospecting', tier: 4, name: '原始探矿',
      prereqs: ['pottery', 'calendar_art'], cost: { stone: 460, knowledge: 450, tools: 11, rope: 9, brick: 9 },
      desc: '辨认岩壁中翠绿的孔雀石与自然铜块，迈出金属时代第一步。',
      effectTag: '解锁「铜矿」与露天铜矿井 · 石工兼采铜',
      goalHint: '研究「原始探矿」开采铜矿'
    },
    {
      id: 'deep_quarry', tier: 4, name: '阶梯采矿',
      prereqs: ['prospecting', 'reinforced_storage'], cost: { stone: 540, copper: 75, knowledge: 520, tools: 14, rope: 10 },
      desc: '沿山崖修筑阶梯作业面与滑道，深采矿脉、大幅提高石铜收益。',
      effectTag: '石工兼采铜 +40% · 矿崖排险与敲石 +25%',
      goalHint: '研究「阶梯采矿」提升采铜与采石收益'
    },
    {
      id: 'timber_bracing', tier: 4, name: '矿道支护',
      prereqs: ['prospecting', 'longhouse_tech'], cost: { lumber: 520, stone: 520, copper: 95, knowledge: 580, tools: 14 },
      desc: '用粗木拱架支撑深层矿道与大跨仓顶，矿井稳产且全仓扩容。',
      effectTag: '铜矿井产出 +30% · 全基础资源上限 +12%',
      goalHint: '研究「矿道支护」拉高铜矿产出与全库容'
    },
    {
      id: 'charcoal_fuel', tier: 4, name: '烧炭蓄热',
      prereqs: ['pottery', 'prospecting'], cost: { lumber: 510, stone: 480, copper: 110, knowledge: 620, brick: 14 },
      fireRelated: true,
      desc: '闷烧硬木制成高热值木炭，火焰温度足以软化铜矿并烧透厚砖。',
      effectTag: '陶砖转化 +10% · 铜矿产出 +15%',
      goalHint: '研究「烧炭蓄热」为高温冶炼准备燃料'
    },
    {
      id: 'ore_washing', tier: 4, name: '淘洗富矿',
      prereqs: ['deep_quarry', 'charcoal_fuel'], cost: { stone: 580, copper: 155, knowledge: 740, tools: 15, brick: 14 },
      desc: '借溪流斜槽淘洗碎矿分离杂石，让每批入炉铜矿纯度与产量大增。',
      effectTag: '铜矿总产出 +20% · 铜矿上限 +18%',
      goalHint: '研究「淘洗富矿」提纯增产铜矿'
    },
    {
      id: 'megalith_plan', tier: 4, name: '巨石奇观筹建',
      prereqs: ['totem_rite', 'calendar_art', 'reinforced_storage'], cost: { stone: 620, lumber: 520, knowledge: 660, brick: 16, rope: 14 },
      desc: '动员全族丈量星轨、勘定中轴，启动跨越数代人的四阶「巨石星阵」大工程！',
      effectTag: '开启四阶奇观「巨石星阵」分段施工',
      goalHint: '研究「巨石奇观筹建」启动四阶奇观大工程'
    },
    {
      id: 'roller_sledges', tier: 4, name: '滚木滑道',
      prereqs: ['megalith_plan', 'timber_bracing'], cost: { lumber: 540, stone: 580, copper: 115, knowledge: 690, rope: 14, tools: 13 },
      desc: '铺设圆木滚道与重绳滑橇搬运数十吨巨石，大幅加速奇观施工与建材运载。',
      effectTag: '奇观各阶造价额外 -8% · 木/石产出 +12%',
      goalHint: '研究「滚木滑道」降低奇观耗材并提速木石'
    },
    {
      id: 'bellows_draft', tier: 4, name: '皮囊鼓风',
      prereqs: ['charcoal_fuel', 'weaving'], cost: { furs: 185, copper: 140, knowledge: 720, rope: 16, brick: 16 },
      fireRelated: true,
      desc: '用厚实熟皮缝制双囊鼓风器，把强风持续送入炉膛大幅提温。',
      effectTag: '自动工匠打造速度 +25% · 冶炼必备前置',
      goalHint: '研究「皮囊鼓风」攻克高温鼓风难题'
    },
    {
      id: 'stone_masonry', tier: 4, name: '巨石砌筑',
      prereqs: ['megalith_plan', 'pottery'], cost: { stone: 740, knowledge: 800, brick: 16, tools: 15 },
      desc: '以榫槽、滚木与泥灰精准修整巨石构件，显著节省大工程与建村耗材。',
      effectTag: '奇观各阶造价 -15% · 建筑涨价指数 -0.01',
      goalHint: '研究「巨石砌筑」降低奇观与建筑成本'
    },
    {
      id: 'copper_tools', tier: 4, name: '锻打红铜工具',
      prereqs: ['bellows_draft', 'deep_quarry'], cost: { stone: 680, copper: 190, knowledge: 860, tools: 16, brick: 15 },
      fireRelated: true,
      desc: '将自然铜与初炼红铜退火锻打出耐用凿斧，百业效率齐头并进。',
      effectTag: '全手工转化 +15% · 食/木/石产出 +15%',
      goalHint: '研究「锻打红铜工具」让生产力跃升'
    },
    {
      id: 'bronze_smelt', tier: 4, name: '高温陶窑与初铜冶炼',
      prereqs: ['bellows_draft', 'copper_tools', 'timber_bracing'], cost: { copper: 260, knowledge: 980, brick: 22, tools: 18, rope: 15 },
      fireRelated: true,
      desc: '建造耐火高温陶窑稳定熔炼孔雀石，成批浇铸出闪耀金红光泽的初铜锭！',
      effectTag: '解锁高温陶窑（铜产 +15% · 陶砖 +6%）',
      goalHint: '研究「高温陶窑与初铜冶炼」并建造高温陶窑'
    },
    {
      id: 'dawn_of_bronze', tier: 4, name: '铜锡初试 · 青铜曙光',
      prereqs: ['bronze_smelt', 'stone_masonry'],
      requiresKiln: true,
      requiresWonderStage: 4,
      cost: { copper: 360, knowledge: 1150, brick: 28, tools: 22 },
      fireRelated: true,
      desc: '在巍然落成的巨石星阵见证下，将伴生锡砂掺入铜液铸出坚硬青铜刃——石器时代圆满落幕！',
      effectTag: '完成第 1 时代收官仪式 · 导出青铜传承档案',
      goalHint: '建好高温陶窑并完工 4/4 奇观后，研究「铜锡初试 · 青铜曙光」迈向青铜时代！'
    }
  ];

  // =========================================================================
  // 5B. 四阶巨石 / 潮汐奇观大工程（分段施工，每阶永久加成）
  // =========================================================================
  const WONDER_INFO = {
    landName: '巨石星阵',
    landSubtitle: '横跨四阶的氏族宏伟奇观，每完成一阶即获永久部落祝福，4/4 落成是青铜收官前提。',
    oceanName: '潮汐玄武巨碑',
    oceanSubtitle: '横跨四阶的深海宏伟奇观，每完成一阶即获永久族群祝福，4/4 落成是青铜收官前提。'
  };

  const WONDER_STAGES = [
    {
      stage: 1,
      name: '夯土奠基',
      oceanName: '礁盘筑基',
      desc: '平整中轴祭台基址并夯实深厚土石地基，为竖立巨石做好准备。',
      oceanDesc: '清理深海平坦礁坪并以玄武条石垒砌稳固基座，抗住深海暗流。',
      cost: { stone: 340, lumber: 260, tools: 10, rope: 8 },
      rewardTag: '永久：士气上限 +4% · 石料与木材产出 +8%',
      oceanRewardTag: '永久：士气上限 +4% · 礁石与海藻产出 +8%'
    },
    {
      stage: 2,
      name: '竖立巨石柱',
      oceanName: '竖起玄武主碑',
      desc: '百人协作以滚木与粗索将巨型石柱矗立成环，铭刻氏族历代传承。',
      oceanDesc: '借浮囊与海藻长索将巨型玄武碑柱稳稳立入基槽，镌刻族群潮汐记忆。',
      cost: { stone: 560, lumber: 360, brick: 16, tools: 16, knowledge: 340 },
      rewardTag: '永久：知识产出 +15% · 知识上限 +100',
      oceanRewardTag: '永久：潮汐记事产出 +15% · 记事上限 +100'
    },
    {
      stage: 3,
      name: '架设星轨横梁',
      oceanName: '镶嵌潮汐铜环',
      desc: '按冬夏至星影精准架设巨石横梁，统筹四季农时与百工协作。',
      oceanDesc: '按大潮周期精准镶嵌测量铜环与发光石标，统筹洋流时令与礁坊协作。',
      cost: { stone: 900, brick: 24, copper: 220, rope: 16, tools: 20, knowledge: 680 },
      rewardTag: '永久：全局产出 +6% · 手工转化 +8%',
      oceanRewardTag: '永久：全局产出 +6% · 手工转化 +8%'
    },
    {
      stage: 4,
      name: '铸嵌初铜圣徽 · 奇观落成',
      oceanName: '点亮热泉铜核 · 巨碑落成',
      desc: '将闪耀赤铜铭纹嵌入巨石星阵中轴，宏伟奇观巍然落成，照亮青铜黎明！',
      oceanDesc: '将精炼赤铜核心嵌合热泉导流导管，潮汐巨碑璀璨落成，照亮深海青铜黎明！',
      cost: { stone: 1320, brick: 34, copper: 380, tools: 26, knowledge: 960 },
      rewardTag: '永久：全局产出再 +8% · 解锁青铜收官条件',
      oceanRewardTag: '永久：全局产出再 +8% · 解锁青铜收官条件'
    }
  ];

  // =========================================================================
  // 5C. 易物市集 · 以物易物方案（基础兑换率受易物市集数量提升，上限严格防套利）
  // =========================================================================
  const BARTER_TRADES = [
    { id: 'food_to_lumber',    from: 'food',   fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'food_to_stone',     from: 'food',   fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_stone',   from: 'lumber', fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_furs',    from: 'lumber', fromAmt: 100, to: 'furs',      toAmt: 50 },
    { id: 'stone_to_lumber',   from: 'stone',  fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'stone_to_copper',   from: 'stone',  fromAmt: 120, to: 'copper',    toAmt: 55 },
    { id: 'furs_to_copper',    from: 'furs',   fromAmt: 80,  to: 'copper',    toAmt: 50 },
    { id: 'food_to_knowledge', from: 'food',   fromAmt: 150, to: 'knowledge', toAmt: 45 }
  ];

  // =========================================================================
  // 5D. 部落理念分岔（2 组互斥传统，每组二选一，永久生效，全水栖双套文案）
  // =========================================================================
  const DOCTRINES = [
    {
      id: 'subsistence_tradition',
      tier: 2,
      unlockTech: 'oral_tradition',
      title: '部落传统 · 生存之道',
      oceanTitle: '部落传统 · 深海生计',
      subtitle: '确立氏族的立族根基（二选一，本时代永久生效）',
      oceanSubtitle: '确立海底部落的立族根基（二选一，本时代永久生效）',
      choices: [
        {
          id: 'nomad_hunt',
          name: '游猎尚武传统',
          oceanName: '海沟围猎传统',
          shortTag: '渔猎 +22% · 战力 +20% · 探路 +20%',
          oceanShortTag: '捕捞 +22% · 守礁 +20% · 探路 +20%',
          desc: '尊崇弓矛勇武与远野巡猎，族人矫健善战，猎获与毛皮丰盈，探路如风。',
          oceanDesc: '尊崇骨矛围猎与海沟巡弋，族人矫健善战，海产与韧皮丰盈，探路如流。',
          effect: '渔猎 +22% · 毛皮 +15% · 守卫战力 +20% · 探路速度 +20%（代价：农产 -8%）',
          oceanEffect: '深海捕捞 +22% · 海兽韧皮 +15% · 守礁战力 +20% · 探路速度 +20%（代价：藻贝产率 -8%）'
        },
        {
          id: 'agrarian_settle',
          name: '农耕定居传统',
          oceanName: '礁坪耕藻传统',
          shortTag: '农产 +20% · 人口 +18% · 仓容 +12%',
          oceanShortTag: '藻田 +20% · 人口 +18% · 洞容 +12%',
          desc: '深耕沃土、修仓囤粮、安居定邑，全族繁衍兴旺且仓库殷实。',
          oceanDesc: '深耕潮汐礁坪、扩凿储鲜窖、安礁重居，全族繁衍兴旺且洞储殷实。',
          effect: '农田/菌床 +20% · 人口增长 +18% · 全基础上限 +12%（代价：守卫战力 -8%）',
          oceanEffect: '藻贝田 +20% · 人口增长 +18% · 全基础上限 +12%（代价：守礁战力 -8%）'
        }
      ]
    },
    {
      id: 'monument_ethos',
      tier: 3,
      unlockTech: 'totem_rite',
      title: '部落精神 · 礼工之辩',
      oceanTitle: '部落精神 · 圣碑与礁工',
      subtitle: '指引新石器与奇观时代的发展重心（二选一，本时代永久生效）',
      oceanSubtitle: '指引珊瑚大邑与巨碑时代的发展重心（二选一，本时代永久生效）',
      choices: [
        {
          id: 'megalith_ritual',
          name: '巨石祭礼崇拜',
          oceanName: '潮汐圣碑崇拜',
          shortTag: '知识 +18% · 士气 +5% · 奇观 -10%',
          oceanShortTag: '记事 +18% · 士气 +5% · 巨碑 -10%',
          desc: '崇尚星历祭典与宏伟巨石圣坛，凝聚全族敬畏之心，学者辈出、奇观易成。',
          oceanDesc: '崇尚月潮圣律与宏伟玄武巨碑，凝聚全族敬畏之心，观潮长老辈出、巨碑易成。',
          effect: '知识 +18% · 士气 +5% · 士气上限 +4% · 奇观造价 -10%（代价：工匠速度 -8%）',
          oceanEffect: '潮汐记事 +18% · 士气 +5% · 士气上限 +4% · 巨碑造价 -10%（代价：工匠速度 -8%）'
        },
        {
          id: 'artisan_craft',
          name: '百工实用巧艺',
          oceanName: '礁坊百工巧艺',
          shortTag: '工匠 +22% · 造价 -5% · 铜矿 +15%',
          oceanShortTag: '工匠 +22% · 造价 -5% · 铜矿 +15%',
          desc: '崇尚精工实作与器物革新，工坊日夜精研，建材省耗且采铜冶炼迅猛。',
          oceanDesc: '崇尚玄武精工与热泉器物革新，礁坊日夜精研，营建省料且热泉采铜迅猛。',
          effect: '工匠速度 +22% · 成品转化 +6% · 建筑造价 -5% · 铜矿 +15%（代价：祭典士气 -4%）',
          oceanEffect: '工匠速度 +22% · 成品转化 +6% · 营建造价 -5% · 热泉铜矿 +15%（代价：庆典士气 -4%）'
        }
      ]
    }
  ];

  // =========================================================================
  // 5E. 石器时代 12 项交互抉择事件（全陆/海双套文案，零水下违禁词）
  // =========================================================================
  const DILEMMA_EVENTS = [
    {
      id: 'wandering_kin', minPop: 2,
      title: '迁徙散族来投', oceanTitle: '漂流散族来投',
      tag: '部落抉择', oceanTag: '海礁抉择',
      desc: '一支在荒野迷途的小股同族疲惫地来到营地边缘，恳求分些口粮与落脚之地。',
      oceanDesc: '一支在暗流中离散的小股同族疲惫地游到礁坪边缘，恳求分些藻贝与避流礁穴。',
      choices: [
        {
          id: 'welcome', label: '慷慨接纳同族', oceanLabel: '敞开礁穴接纳',
          cost: { food: 28 },
          desc: '若有空闲居所立刻迎来 +1 新族人；满员则获 士气 +8%(60s) 与知识灵感。',
          oceanDesc: '若有空闲礁穴立刻迎来 +1 新族人；满员则获 士气 +8%(60s) 与潮汐记事。',
          effect: { addPopOrBuff: true, moraleBonus: 8, duration: 60, fallbackRes: { knowledge: 14, food: 10 }, buffName: '同族齐心', oceanBuffName: '同礁齐心' }
        },
        {
          id: 'exchange', label: '赠粮换取技艺', oceanLabel: '赠贝换取秘法',
          cost: { food: 18 },
          desc: '赠予路粮换取外域经验：获 知识 +20（未解锁则获建材 +26）。',
          oceanDesc: '赠予藻贝换取远礁经验：获 潮汐记事 +20（未解锁则获礁材 +26）。',
          effect: { res: { knowledge: 20 }, fallbackRes: { lumber: 16, stone: 14 } }
        },
        {
          id: 'decline', label: '婉拒并紧守营地', oceanLabel: '婉拒并紧守礁坪',
          desc: '省下口粮、凝聚守备：全产出 +5%（持续 45 秒）。',
          oceanDesc: '省下藻贝、凝聚礁防：全产出 +5%（持续 45 秒）。',
          effect: { buff: { prodMult: 1.05, duration: 45, label: '紧守自强', oceanLabel: '紧守礁坪' } }
        }
      ]
    },
    {
      id: 'amber_vein', minPop: 2,
      title: '异彩矿岩现世', oceanTitle: '荧光矿脉现世',
      tag: '矿藏奇遇', oceanTag: '深海奇遇',
      desc: '采石族人在岩缝深处发现了一块温润透亮的天然矿晶，部落众人议论纷纷。',
      oceanDesc: '采礁族人在玄武岩缝发现了一簇幽蓝发光的深海矿晶，礁群众人议论纷纷。',
      choices: [
        {
          id: 'study', label: '献予长老研习', oceanLabel: '献予长老观测',
          desc: '获得 知识 +26，知识产出 +20%（持续 60 秒）。',
          oceanDesc: '获得 潮汐记事 +26，记事产出 +20%（持续 60 秒）。',
          effect: { res: { knowledge: 26 }, fallbackRes: { food: 24, lumber: 20 }, buff: { knowledgeMult: 1.20, duration: 60, label: '矿晶启智', oceanLabel: '荧晶启智' } }
        },
        {
          id: 'knap', label: '敲作精良利器', oceanLabel: '磨作锋利礁刃',
          desc: '获得 石料 +45；若已解锁工坊额外 +3 成品工具。',
          oceanDesc: '获得 玄武礁石 +45；若已解锁礁坊额外 +3 骨礁工具。',
          effect: { res: { stone: 45 }, fallbackRes: { lumber: 35 }, craft: { tools: 3 } }
        },
        {
          id: 'revere', label: '陈列聚落振奋人心', oceanLabel: '悬于礁心振奋人心',
          desc: '全族欢呼雀跃：士气 +10%（持续 75 秒）。',
          oceanDesc: '幽蓝微光照亮礁群：士气 +10%（持续 75 秒）。',
          effect: { buff: { moraleBonus: 10, duration: 75, label: '奇石吉兆', oceanLabel: '荧脉吉兆' } }
        }
      ]
    },
    {
      id: 'migrating_herd', minPop: 3,
      title: '迁徙兽群过境', oceanTitle: '洄游鱼潮过境',
      tag: '野外良机', oceanTag: '洋流良机',
      desc: '大批迁徙鹿群正沿着河谷缓缓经过，这是难得的大猎良机，但也需全族奔忙。',
      oceanDesc: '浩荡的远洋洄游鱼群正沿洋流涌过礁湾，这是难得的丰捞良机，但也暗藏暗流辛劳。',
      choices: [
        {
          id: 'all_out', label: '全力合围捕猎', oceanLabel: '全力张网围捞',
          desc: '大获丰收：食物 +68、毛皮 +24；但奔波劳累 士气 -4%（45秒）。',
          oceanDesc: '大获丰收：海藻贝肉 +68、海兽韧皮 +24；但逆流辛劳 士气 -4%（45秒）。',
          effect: { res: { food: 68, furs: 24 }, buff: { moraleBonus: -4, duration: 45, label: '围猎疲惫', oceanLabel: '逆流疲惫' } }
        },
        {
          id: 'steady', label: '稳健截留边缘', oceanLabel: '稳健守流捕捞',
          desc: '稳妥收获：食物 +38、毛皮 +12，毫无损耗。',
          oceanDesc: '稳妥收获：海藻贝肉 +38、海兽韧皮 +12，毫无损耗。',
          effect: { res: { food: 38, furs: 12 } }
        },
        {
          id: 'track', label: '记下迁徙规律', oceanLabel: '记录洄游潮律',
          desc: '获得 知识 +22，渔猎产出 +20%（持续 75 秒）。',
          oceanDesc: '获得 潮汐记事 +22，深海捕捞 +20%（持续 75 秒）。',
          effect: { res: { knowledge: 22 }, fallbackRes: { food: 28 }, buff: { huntMult: 1.20, duration: 75, label: '熟知兽道', oceanLabel: '熟知鱼汛' } }
        }
      ]
    },
    {
      id: 'storm_omen', minPop: 3,
      title: '天际彩晕异象', oceanTitle: '深海奇潮涡流',
      tag: '季候征兆', oceanTag: '潮汐征兆',
      desc: '天际浮现罕见彩晕，老人们说这是季风骤变的前兆，族人心神微动。',
      oceanDesc: '海底涌起罕见的发光涡流，观潮老者说这是洋流转向的前兆，族人心神微动。',
      choices: [
        {
          id: 'reinforce', label: '趁机加固储仓', oceanLabel: '趁机加固储洞',
          cost: { lumber: 34, stone: 24 },
          desc: '抢收固仓：食物 +42，全局产出 +8%（持续 75 秒）。',
          oceanDesc: '抢收固洞：海藻贝肉 +42，全局产出 +8%（持续 75 秒）。',
          effect: { res: { food: 42 }, buff: { prodMult: 1.08, duration: 75, label: '未雨绸缪', oceanLabel: '稳固礁防' } }
        },
        {
          id: 'feast', label: '举行欢聚祈安', oceanLabel: '举行暖流欢聚',
          cost: { food: 30 },
          desc: '安定族心：士气 +12%（持续 80 秒）。',
          oceanDesc: '安定礁心：士气 +12%（持续 80 秒）。',
          effect: { buff: { moraleBonus: 12, duration: 80, label: '安和欢聚', oceanLabel: '暖潮欢聚' } }
        },
        {
          id: 'record', label: '冷静观象记事', oceanLabel: '冷静观流刻石',
          desc: '记入部落历法：知识 +26。',
          oceanDesc: '刻入潮汐石标：潮汐记事 +26。',
          effect: { res: { knowledge: 26 }, fallbackRes: { stone: 28 } }
        }
      ]
    },
    {
      id: 'master_knapper', minPop: 4,
      title: '巧手工匠顿悟', oceanTitle: '巧手礁匠顿悟',
      tag: '匠艺突破', oceanTag: '礁艺突破',
      desc: '一位年轻族人摸索出更利落的石片剥离手法，能显著提速器作，但需耗一批原料试制。',
      oceanDesc: '一位年轻族人摸索出更利落的黑曜贝刃打磨手法，能显著提速器具加工，但需耗一批原料试制。',
      choices: [
        {
          id: 'sponsor', label: '拨料全力试制', oceanLabel: '拨礁材全力试制',
          cost: { lumber: 30, stone: 30 },
          desc: '工匠速度 +30%（90秒），若已解锁工坊立刻获 +4 工具。',
          oceanDesc: '工匠速度 +30%（90秒），若已解锁礁坊立刻获 +4 骨礁工具。',
          effect: { craft: { tools: 4 }, buff: { craftSpeedMult: 1.30, duration: 90, label: '匠心疾作', oceanLabel: '礁坊疾作' } }
        },
        {
          id: 'teach', label: '广授手法于众', oceanLabel: '广授巧法于众',
          desc: '知识 +20，全局产出 +6%（持续 60 秒）。',
          oceanDesc: '潮汐记事 +20，全局产出 +6%（持续 60 秒）。',
          effect: { res: { knowledge: 20 }, fallbackRes: { food: 26 }, buff: { prodMult: 1.06, duration: 60, label: '技艺共享', oceanLabel: '巧艺共享' } }
        },
        {
          id: 'save', label: '留存原料稳步推进', oceanLabel: '留存礁材稳步推进',
          desc: '整顿堆料场：木材 +32、石料 +32。',
          oceanDesc: '整顿储洞堆场：海藻韧木 +32、玄武礁石 +32。',
          effect: { res: { lumber: 32, stone: 32 } }
        }
      ]
    },
    {
      id: 'blight_scare', minPop: 4,
      title: '储粮受潮隐患', oceanTitle: '储窖暖流渗入',
      tag: '储藏考验', oceanTag: '保鲜考验',
      desc: '连日湿气渗入储粮堆，若不及时翻晒抢救，恐损及近期的存粮。',
      oceanDesc: '一股异常暖流渗入储鲜窖，若不及时疏导冷流，恐损及近期的贝肉存货。',
      choices: [
        {
          id: 'rescue', label: '动员族人抢救翻整', oceanLabel: '动员族人疏导冷流',
          cost: { lumber: 24 },
          desc: '保住仓粮并抢收 食物 +30，士气 +5%（持续 55 秒）。',
          oceanDesc: '保住鲜窖并抢收 海藻贝肉 +30，士气 +5%（持续 55 秒）。',
          effect: { res: { food: 30 }, buff: { moraleBonus: 5, duration: 55, label: '护仓有功', oceanLabel: '护窖有功' } }
        },
        {
          id: 'share_meal', label: '趁鲜分食庆餐', oceanLabel: '趁鲜分食庆宴',
          cost: { food: 22 },
          desc: '化险为喜：士气 +11%（持续 75 秒）。',
          oceanDesc: '化险为喜：士气 +11%（持续 75 秒）。',
          effect: { buff: { moraleBonus: 11, duration: 75, label: '丰膳振心', oceanLabel: '鲜宴振心' } }
        },
        {
          id: 'select_seed', label: '挑拣耐储良种', oceanLabel: '挑拣耐温良种',
          desc: '挑去受损部分换来良种：食物产出 +18%（持续 85 秒）。',
          oceanDesc: '挑去受损部分换来良种：藻贝产出 +18%（持续 85 秒）。',
          effect: { buff: { foodMult: 1.18, duration: 85, label: '良种优育', oceanLabel: '良藻优育' } }
        }
      ]
    },
    {
      id: 'neighbor_traders', minPop: 5,
      title: '远方行商偶遇', oceanTitle: '远礁行旅偶遇',
      tag: '部族往来', oceanTag: '礁群往来',
      desc: '一支背负异地石料与毛皮的友好氏族途经外围，愿以物资互通有无。',
      oceanDesc: '一支驮载异域礁石与韧皮的友好远礁旅队途经外围，愿以海产矿石互通有无。',
      choices: [
        {
          id: 'swap_stone', label: '以食换取石料与毛皮', oceanLabel: '以贝肉换礁石与韧皮',
          cost: { food: 55 },
          desc: '即时换得：石料 +58、毛皮 +26。',
          oceanDesc: '即时换得：玄武礁石 +58、海兽韧皮 +26。',
          effect: { res: { stone: 58, furs: 26 }, fallbackRes: { lumber: 45 } }
        },
        {
          id: 'swap_lore', label: '以建材换取知识与矿样', oceanLabel: '以藻木换记事与矿样',
          cost: { lumber: 55 },
          desc: '即时换得：知识 +34；若已解锁铜矿再获 +28 铜矿。',
          oceanDesc: '即时换得：潮汐记事 +34；若已解锁热泉铜矿再获 +28 热泉铜矿。',
          effect: { res: { knowledge: 34, copper: 28 }, fallbackRes: { stone: 48 } }
        },
        {
          id: 'befriend', label: '热情款待结为友邻', oceanLabel: '以暖流礼遇结为友礁',
          cost: { food: 30 },
          desc: '士气 +8% 且全局产出 +6%（持续 75 秒）。',
          oceanDesc: '士气 +8% 且全局产出 +6%（持续 75 秒）。',
          effect: { buff: { moraleBonus: 8, prodMult: 1.06, duration: 75, label: '友邻互助', oceanLabel: '友礁互助' } }
        }
      ]
    },
    {
      id: 'ancient_fossil', minPop: 4,
      title: '远古巨兽遗骸', oceanTitle: '深沟巨兽化石',
      tag: '考古发现', oceanTag: '深海遗迹',
      desc: '溪谷塌方露出一具史前巨兽的完整骨骸，坚硬如石且蕴含久远生命脉络。',
      oceanDesc: '海沟岩滑露出一具史前巨兽的完整骨骸，坚硬胜礁且蕴含久远海洋记忆。',
      choices: [
        {
          id: 'research', label: '研读骨骼脉络', oceanLabel: '研读巨骸纹理',
          desc: '获得 知识 +36（未解锁则获石料 +42）。',
          oceanDesc: '获得 潮汐记事 +36（未解锁则获玄武礁石 +42）。',
          effect: { res: { knowledge: 36 }, fallbackRes: { stone: 42, food: 22 } }
        },
        {
          id: 'harvest_bone', label: '拆取坚骨制具', oceanLabel: '拆取巨骨制器',
          desc: '获得 石料 +52、毛皮 +18，若解锁工坊再获 +3 工具。',
          oceanDesc: '获得 玄武礁石 +52、海兽韧皮 +18，若解锁礁坊再获 +3 骨礁工具。',
          effect: { res: { stone: 52, furs: 18 }, craft: { tools: 3 } }
        },
        {
          id: 'monument', label: '立骨提振全族胆气', oceanLabel: '竖骸提振礁群胆气',
          desc: '士气 +9% 且渔猎产出 +18%（持续 80 秒）。',
          oceanDesc: '士气 +9% 且深海捕捞 +18%（持续 80 秒）。',
          effect: { buff: { moraleBonus: 9, huntMult: 1.18, duration: 80, label: '巨兽之勇', oceanLabel: '巨骸之勇' } }
        }
      ]
    },
    {
      id: 'harvest_bumper', minPop: 3,
      title: '水土丰沛吉年', oceanTitle: '丰沛暖流奇汛',
      tag: '丰收喜讯', oceanTag: '丰汛喜讯',
      desc: '今年溪谷风调雨顺，野果与食源长势格外喜人，部落面临如何善用丰收的抉择。',
      oceanDesc: '本季礁坪浮游极盛，巨藻与双壳贝长势格外喜人，部落面临如何善用丰汛的抉择。',
      choices: [
        {
          id: 'stockpile', label: '尽数归仓备寒', oceanLabel: '尽数入窖备寒',
          desc: '立刻充实储备：食物 +80。',
          oceanDesc: '立刻充实冷窖：海藻贝肉 +80。',
          effect: { res: { food: 80 } }
        },
        {
          id: 'banquet', label: '摆宴犒劳百工', oceanLabel: '设宴犒劳礁众',
          desc: '食物 +26，士气 +10%（持续 80 秒）。',
          oceanDesc: '海藻贝肉 +26，士气 +10%（持续 80 秒）。',
          effect: { res: { food: 26 }, buff: { moraleBonus: 10, duration: 80, label: '丰收欢宴', oceanLabel: '丰汛欢宴' } }
        },
        {
          id: 'breed', label: '选育良种传世', oceanLabel: '选育良藻传世',
          desc: '知识 +18，食物产出 +22%（持续 90 秒）。',
          oceanDesc: '潮汐记事 +18，藻贝产出 +22%（持续 90 秒）。',
          effect: { res: { knowledge: 18 }, buff: { foodMult: 1.22, duration: 90, label: '丰产良种', oceanLabel: '丰产良藻' } }
        }
      ]
    },
    {
      id: 'rival_scouts', minPop: 5,
      title: '陌路探子现踪', oceanTitle: '陌路游骑现踪',
      tag: '边境讯息', oceanTag: '外海讯息',
      desc: '外围发现了陌生氏族留下的路标与行迹，不知来意是友是敌。',
      oceanDesc: '外围海沟发现了陌生氏族留下的珊瑚路标与游痕，不知来意是友是敌。',
      choices: [
        {
          id: 'gift', label: '主动馈赠示好', oceanLabel: '主动赠贝示好',
          cost: { food: 40 },
          desc: '化干戈为交流：换回 知识 +30、木材 +42。',
          oceanDesc: '化戒备为交流：换回 潮汐记事 +30、海藻韧木 +42。',
          effect: { res: { knowledge: 30, lumber: 42 } }
        },
        {
          id: 'alert', label: '严阵设防戒备', oceanLabel: '严阵布礁戒备',
          cost: { lumber: 34 },
          desc: '士气 +7%（90秒），巡防顺带获 毛皮 +24。',
          oceanDesc: '士气 +7%（90秒），巡礁顺带获 海兽韧皮 +24。',
          effect: { res: { furs: 24 }, fallbackRes: { food: 30 }, buff: { moraleBonus: 7, duration: 90, label: '严防戒备', oceanLabel: '严礁戒备' } }
        },
        {
          id: 'shadow', label: '暗中追踪踏勘', oceanLabel: '暗中尾随踏勘',
          desc: '顺藤摸瓜找到富矿点：石料 +46、知识 +16。',
          oceanDesc: '顺流摸索找到富礁点：玄武礁石 +46、潮汐记事 +16。',
          effect: { res: { stone: 46, knowledge: 16 } }
        }
      ]
    },
    {
      id: 'elder_debate', minPop: 6,
      title: '长老革新之争', oceanTitle: '观潮长老革新之争',
      tag: '部族议事', oceanTag: '礁台议事',
      desc: '两位德高望重的长老就“严守古法稳产”还是“放手试制新器”争执不下，请你拍板。',
      oceanDesc: '两位德高望重的观潮长老就“严守古潮稳产”还是“放手试制新器”争执不下，请你拍板。',
      choices: [
        {
          id: 'innovate', label: '支持匠作革新', oceanLabel: '支持礁艺革新',
          cost: { food: 35 },
          desc: '知识 +42，自动工匠速度 +28%（持续 90 秒）。',
          oceanDesc: '潮汐记事 +42，自动工匠速度 +28%（持续 90 秒）。',
          effect: { res: { knowledge: 42 }, buff: { craftSpeedMult: 1.28, duration: 90, label: '匠艺革新', oceanLabel: '礁艺革新' } }
        },
        {
          id: 'tradition', label: '支持稳固食本', oceanLabel: '支持稳固藻本',
          desc: '食物产出 +20%、士气 +5%（持续 90 秒）。',
          oceanDesc: '藻贝产出 +20%、士气 +5%（持续 90 秒）。',
          effect: { buff: { foodMult: 1.20, moraleBonus: 5, duration: 90, label: '厚本安族', oceanLabel: '厚藻安礁' } }
        },
        {
          id: 'balance', label: '折中兼收并蓄', oceanLabel: '折中兼采众长',
          desc: '部落和谐并进：全局产出 +7%（持续 75 秒）。',
          oceanDesc: '礁群和谐并进：全局产出 +7%（持续 75 秒）。',
          effect: { buff: { prodMult: 1.07, duration: 75, label: '兼收并蓄', oceanLabel: '海纳百川' } }
        }
      ]
    },
    {
      id: 'copper_meteor', minPop: 6,
      title: '天降赤矿奇石', oceanTitle: '裂隙涌出赤铜块',
      tag: '金属曙光', oceanTag: '热泉奇矿',
      desc: '一块泛着暗红金属光泽的奇异矿石滚落山麓，锤击竟能延展变形！',
      oceanDesc: '海底热泉一次强喷涌出数块泛着赤红光泽的天然纯铜团块，敲击竟能延展变形！',
      choices: [
        {
          id: 'smelt_study', label: '敲研赤矿奥秘', oceanLabel: '测研赤铜奥秘',
          desc: '若已解锁铜矿获 铜矿 +48 与知识 +32；否则获石料 +70、知识 +32。',
          oceanDesc: '若已解锁热泉铜矿获 铜矿 +48 与记事 +32；否则获玄武礁石 +70、记事 +32。',
          effect: { res: { copper: 48, knowledge: 32 }, fallbackRes: { stone: 70, knowledge: 32 } }
        },
        {
          id: 'forge_gear', label: '精制成批器坯', oceanLabel: '锻压成批器坯',
          desc: '若已解锁砖/工具获 砖坯 +5、工具 +4；否则获木材 +50、石料 +55。',
          oceanDesc: '若已解锁岩砖/工具获 火山岩砖 +5、骨礁工具 +4；否则获海藻韧木 +50、玄武礁石 +55。',
          effect: { craft: { brick: 5, tools: 4 }, fallbackRes: { lumber: 50, stone: 55 } }
        },
        {
          id: 'display', label: '展示全族鼓舞志气', oceanLabel: '巡展全礁鼓舞志气',
          desc: '士气 +12% 且全局产出 +8%（持续 80 秒）。',
          oceanDesc: '士气 +12% 且全局产出 +8%（持续 80 秒）。',
          effect: { buff: { moraleBonus: 12, prodMult: 1.08, duration: 80, label: '赤铜奇兆', oceanLabel: '热泉铜兆' } }
        }
      ]
    }
  ];

  // =========================================================================
  // 6. 连续四季轮回与天气规则（废除生硬昼夜切黑，平滑流转春夏秋冬）
  // =========================================================================
  const DAYS_PER_SEASON = 20;
  const SEASON_DURATION_SECONDS = 80.0; // 每季约 80 秒（1x），seasonProgress 0.0 -> 4.0 平滑循环
  const SECONDS_PER_DAY = SEASON_DURATION_SECONDS / DAYS_PER_SEASON; // 4.0s / 天

  const SEASONS = [
    {
      id: 'spring', name: '春季', icon: '🌸', oceanIcon: '🌊',
      chip: '🌸 春季 · 新芽暖风',
      oceanChip: '🌊 春季 · 浮游暖潮',
      foodMult: 1.12, winterCold: false, summerHeat: false,
      desc: '新芽暖风，万物复苏，食物产出 +12%',
      oceanDesc: '浮游暖潮，藻贝产出 +12%'
    },
    {
      id: 'summer', name: '夏季', icon: '☀', oceanIcon: '☀',
      chip: '☀ 夏季 · 盛日丰茂',
      oceanChip: '☀ 夏季 · 透亮碧流',
      foodMult: 1.08, winterCold: false, summerHeat: true,
      desc: '盛日丰茂，日照充沛，作物生长快，偶发酷旱',
      oceanDesc: '透亮碧流，上层透光充沛，偶发贫营养期'
    },
    {
      id: 'autumn', name: '秋季', icon: '🍁', oceanIcon: '🪸',
      chip: '🍁 秋季 · 金叶麦浪',
      oceanChip: '🪸 秋季 · 琥珀丰汛',
      foodMult: 1.20, winterCold: false, summerHeat: false,
      desc: '金叶麦浪，丰收时节，食物收获 +20%',
      oceanDesc: '琥珀丰汛，富营养海产收获 +20%'
    },
    {
      id: 'winter', name: '冬季', icon: '❄', oceanIcon: '❄',
      chip: '❄ 冬季 · 霜雪清辉',
      oceanChip: '❄ 冬季 · 寒流清澈',
      foodMult: 0.72, winterCold: true, summerHeat: false,
      desc: '霜雪清辉，寒风凛冽，农产 -28%，怕冷物种更受影响',
      oceanDesc: '寒流清澈，深海寒流涌动，藻贝 -28%，怕冷物种更受影响'
    }
  ];

  const WEATHERS = {
    sunny:   { id: 'sunny',   landName: '晴暖', oceanName: '透亮暖流', icon: '☀',  prodMult: 1.03, moraleMod: 3,   isSunny: true,  isWet: false, isDrought: false, isCold: false },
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
      { id: 'boar',    name: '饥饿野猪群', power: 16, zone: 'farm',   loot: { food: 42, furs: 16 }, sprite: 'spr_raider_land' },
      { id: 'wolves',  name: '荒野掠食兽群', power: 26, zone: 'river',  loot: { food: 65, furs: 26 }, sprite: 'spr_raider_land' },
      { id: 'raiders', name: '流浪抢掠猎团', power: 38, zone: 'hearth', loot: { food: 80, stone: 45, furs: 30, tools: 2 }, sprite: 'spr_raider_land' }
    ],
    ocean: [
      { id: 'shark',   name: '巡游古鲨群', power: 16, zone: 'river',  loot: { food: 48, furs: 16 }, sprite: 'spr_raider_ocean' },
      { id: 'crab',    name: '巨螯礁蟹群', power: 26, zone: 'farm',   loot: { food: 65, stone: 35 }, sprite: 'spr_raider_ocean' },
      { id: 'squid',   name: '深沟掠食群', power: 38, zone: 'hearth', loot: { food: 85, furs: 32, tools: 2 }, sprite: 'spr_raider_ocean' }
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
      longhouse: isAquatic ? '多室珊瑚大穴' : '木石长屋',
      farm: isAquatic
        ? '潮汐藻贝田'
        : (isFungi ? '腐木菌床' : (isCarnivore ? '烟熏狩猎架' : (isPlant ? '日光沃土畦' : '开垦农田'))),
      pasture: isAquatic ? '圈养鱼礁' : '驯化畜栏',
      lumber_camp: isAquatic ? '巨藻采收站' : (isPlant ? '枯枝林场' : '伐木营地'),
      quarry_pit: isAquatic ? '火山岩矿坑' : '采石坑',
      shed: isAquatic ? '礁岩储藏洞' : '储物棚',
      granary: isAquatic ? '冷流储鲜窖' : (isFungi ? '孢子营养窖' : (isCarnivore ? '熏肉冷窖' : '架空粮仓')),
      hunting_camp: isAquatic ? '洋流渔猎站' : (isCarnivore ? '围猎大营' : '渔猎营棚'),
      workshop: isAquatic ? '礁石工坊' : '石器工坊',
      weaver: isAquatic ? '编藻坊' : '织布坊',
      irrigation: isAquatic ? '洋流导流渠' : (isFungi ? '湿润滴灌沟' : '灌溉水渠'),
      elder_circle: isAquatic ? '热泉议事礁' : (isFungi ? '菌网中枢' : '长老火塘'),
      market: isAquatic ? '礁湾易货礁' : '易物市集',
      palisade: isAquatic ? '珊瑚哨戒阵' : '木栅哨塔',
      totem: isAquatic ? '潮汐石碑' : '图腾广场',
      copper_mine: isAquatic ? '热泉铜矿口' : '露天铜矿井',
      kiln: isAquatic ? '热泉熔铸室' : '高温陶窑'
    };

    const buildingDescs = isAquatic ? {
      housing: '用珊瑚石块与巨藻索搭出避流礁穴，每座提供 +2 人口上限。',
      longhouse: '扩凿多层珊瑚石室与承压穹顶，每座提供 +5 人口上限、+2% 部落士气，并缓解高人口拥挤压力。',
      farm: '在礁坪围出潮汐藻贝田，每片提升藻贝农产出 +12% 并提供微量基础收成。',
      pasture: '在礁湾围设富藻鱼贝圈养礁池，稳定产出海藻贝肉与海兽韧皮，每座额外 +100 贝肉上限。',
      lumber_camp: '集中捆扎巨藻茎柄与打磨礁刃，每座 +10% 采藻效率、+55 海藻韧木上限。',
      quarry_pit: '沿海底玄武岩壁撬采礁石，每座 +10% 采礁效率、+55 玄武礁石上限。',
      shed: '开凿在礁岩壁里的公用储藏洞，大幅提高海藻韧木、礁石、韧皮与铜矿上限。',
      granary: '引深海冷流循环保鲜的珊瑚玄武穹顶窖，每座 +240 海藻贝肉上限，首座使腐败减半。',
      hunting_camp: '设在海沟洋流口的捕捞据点，每座 +2 深海渔手岗位、+10% 捕捞收获、+25 韧皮上限。',
      workshop: '以玄武礁砧与巨砗磲台搭建的海底工坊，每座 +1 工匠岗位、+10% 自动打造速度。',
      weaver: '用密织海藻韧丝编结耐压护网与大索，每座 +1 工匠岗位、海藻绳网转化 +4%（最高 +12%）、士气 +2%。',
      irrigation: '开凿礁石导流沟把富营养洋流引入藻贝田，每条令藻贝产出 +18%，减轻贫营养期损失。',
      elder_circle: '围绕海底热泉的议事礁台，以声波、变色与刻石记事，每座 +1 观潮长老、+100 潮汐记事上限。',
      market: '在暖流交汇礁坪开辟的易货交换礁台，解锁「礁湾易货」调剂余缺，每座提升兑换比率并 +2% 全局产出（最高 +8%）。',
      palisade: '布设棘刺珊瑚礁阵与发光珍珠哨塔，每座 +2 礁阵守卫岗位、+25% 袭扰防御。',
      totem: '竖起刻满族群记忆的潮汐石碑与发光纹环，每座 +6% 士气、+2% 士气上限。',
      copper_mine: '顺着海底热泉裂隙开采富铜硫化物矿脉，每座自动产出 +0.90 热泉铜矿/秒，+55 上限。',
      kiln: '扣在超高温海底热泉裂隙上的封闭玄武岩熔铸室，每座提升热泉铜矿产出 +15%、火山岩砖转化 +6%（最高 +12%），也是开启青铜曙光的必备设施！'
    } : {};

    const buildingShortFx = isAquatic ? {
      longhouse: '+5 人口上限 · 士气 +2%',
      farm: '藻贝 +12% · +0.15 贝肉/秒',
      pasture: '+0.45 贝肉/s · +0.40 韧皮/s · 贝限 +100',
      lumber_camp: '藻木 +10% · 上限 +55',
      quarry_pit: '礁石 +10% · 上限 +55',
      shed: '藻/石 +100 · 皮 +60 · 铜 +50 上限',
      granary: '贝肉上限 +240 · 冷流保鲜',
      hunting_camp: '+2 深海渔手 · 捕捞 +10%',
      workshop: '+1 工匠 · 打造速度 +10%',
      weaver: '+1 工匠 · 绳网 +4% · 士气 +2%',
      irrigation: '藻贝产出 +18% · 抗贫营养',
      elder_circle: '+1 观潮长老 · 记事上限 +100',
      market: '解锁礁湾易货 · 全局 +2%',
      palisade: '+2 礁阵守卫 · 守家 +25%',
      copper_mine: '+0.90 热泉铜矿/秒 · 上限 +55',
      kiln: '铜产 +15% · 岩砖 +6% · 收官必备'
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
      crafter: '在礁石工坊与编藻坊自动把原材料打造成骨礁工具、海藻绳网或火山岩砖。',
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
      // Act 1 (9)
      club: {
        name: '礁骨长矛',
        desc: '削尖硬骨与玄武岩片，捕猎海鱼海兽更顺手，并能驱赶深海小兽。',
        effectTag: '手动捕捞/采藻 +50% · 开辟洋流渔猎海沟',
        goalHint: '攒 10 海藻韧木研究「礁骨长矛」'
      },
      flint_knap: {
        name: '碎壳磨刃',
        desc: '反复敲击硬壳与黑曜玄武岩边缘，磨出规整锋利的深海石刃。',
        effectTag: '全手动采集 +25% · 采礁产出 +10%',
        goalHint: '研究「碎壳磨刃」打磨锋利玄武石刃'
      },
      bone_tools: {
        name: '贝刃与石器',
        desc: '用坚硬贝壳和火山岩片做成刮刀与凿具，开启采岩与礁穴。',
        effectTag: '解锁玄武礁石采集 · 开辟火山岩矿崖',
        goalHint: '研究「贝刃与石器」解锁玄武礁石'
      },
      bone_carving: {
        name: '贝骨精雕',
        desc: '用锋利黑曜岩片细雕海兽骨钩、贝针与潮纹刻符，捕捞更精准且鼓舞礁心。',
        effectTag: '手动追猎捕捞 +25% · 基础士气 +2%',
        goalHint: '研究「贝骨精雕」强化深海捕捞与士气'
      },
      fire: {
        name: '引热泉取暖',
        desc: '围拢海底热泉喷口温热海产、抵御深海寒流，提振士气并省下口粮。',
        effectTag: '士气 +8% · 口粮消耗 -12% · 寒流恒温',
        goalHint: '研究「引热泉取暖」引通海底热泉'
      },
      shelter: {
        name: '营建礁穴',
        desc: '用珊瑚石块与巨藻索搭出避流礁穴，迎来首批族人。',
        effectTag: '解锁礁穴居所、人口增长与岗位分工',
        goalHint: '研究「营建礁穴」迎来首批族人'
      },
      basketry: {
        name: '编藻提篮',
        desc: '用柔韧巨藻茎叶编织提篮与储囊，一次带回更多礁贝藻木并扩充储量。',
        effectTag: '贝/藻/礁石上限 +35 · 手动贝/藻 +25%',
        goalHint: '研究「编藻提篮」扩大储量并提速采集'
      },
      herbalism: {
        name: '药藻辨识',
        desc: '辨识疗伤海绵与清毒药藻，守护族人康健、加快繁衍并减轻伤损。',
        effectTag: '人口增长 +15% · 袭扰损失 -15%',
        goalHint: '研究「药藻辨识」守护海底部落康健'
      },
      sundial: {
        name: '潮汐石标',
        desc: '立起测潮石柱记录涨落潮与月相周期，开启潮汐记事与海流历法。',
        effectTag: '解锁「潮汐记事」与海流历法 · 基础 +0.35 记事/秒',
        goalHint: '研究「潮汐石标」开启潮汐记事与四季'
      },
      // Act 2 (13)
      farming: {
        name: '潮汐藻贝养殖',
        desc: '在礁坪围出潮汐藻贝田，稳定培育巨藻与贝类。',
        effectTag: '开辟潮汐藻贝田 · 解锁藻贝田与藻贝农',
        goalHint: '研究「潮汐藻贝养殖」稳住部落海产'
      },
      stone_axe: {
        name: '礁刃采藻',
        desc: '用锋利玄武岩片收割坚韧巨藻柄，大幅提升建材产量。',
        effectTag: '解锁巨藻采收站与采藻工岗位 · 可采高大巨藻丛',
        goalHint: '研究「礁刃采藻」自动采收海藻韧木'
      },
      quarrying: {
        name: '采掘火山岩',
        desc: '用硬岩楔撬开海底玄武岩壁，源源不断开采礁石。',
        effectTag: '解锁火山岩矿坑与礁石工岗位',
        goalHint: '研究「采掘火山岩」稳定开采玄武礁石'
      },
      bow_spear: {
        name: '弹射骨镖',
        desc: '用弹性巨藻韧筋与礁骨制成水下弹射骨镖，围猎更准、礁阵防卫更强。',
        effectTag: '深海捕捞产出 +20% · 礁阵守卫战力 +25%',
        goalHint: '研究「弹射骨镖」强化捕捞与防卫'
      },
      storage: {
        name: '开凿礁岩储洞',
        desc: '掏挖礁岩储藏洞与冷流储鲜窖，大幅提高全资源库容。',
        effectTag: '解锁礁岩储藏洞与冷流储鲜窖（保鲜、破上限必备）',
        goalHint: '研究「开凿礁岩储洞」扩大库容并建冷流窖'
      },
      cordage: {
        name: '海藻索网',
        desc: '把巨藻纤维搓成强韧海索与捕鱼大网，提升洋流捕捞与海兽韧皮收益。',
        effectTag: '解锁海兽韧皮、海藻绳网、洋流渔猎站与深海渔手',
        goalHint: '研究「海藻索网」解锁海兽韧皮与深海捕捞'
      },
      wood_joinery: {
        name: '礁榫捆锁',
        desc: '以巨藻长索与玄武石榫咬合礁穴拱顶，筑穴更稳固省料，礁坊器作更顺手。',
        effectTag: '营建造价 -4% · 自动工匠速度 +12%',
        goalHint: '研究「礁榫捆锁」省料营建并提速礁坊'
      },
      drying_smoke: {
        name: '冷流盐渍',
        desc: '将海产引入深海浓盐冷泉池浸渍保鲜，大幅减缓储窖内贝肉腐败。',
        effectTag: '贝肉腐败 -35% · 冷窖保鲜时长 +50%',
        goalHint: '研究「冷流盐渍」减少储窖腐败损耗'
      },
      seasonal_cellar: {
        name: '深冷保鲜窟',
        desc: '开凿深层恒冷保鲜石窟贮藏盐渍海产，从容度过深海寒流季。',
        effectTag: '寒流藻贝减幅减半 · 冷窖容积额外 +15%',
        goalHint: '研究「深冷保鲜窟」稳度深海寒流'
      },
      workshop_tech: {
        name: '礁石工坊',
        desc: '建起专门的礁砧工坊，安排工匠持续打造骨礁工具与海藻索网。',
        effectTag: '解锁骨礁工具、礁石工坊与工匠岗位',
        goalHint: '研究「礁石工坊」开启骨礁工具与自动工匠'
      },
      polished_stone: {
        name: '精磨黑曜刃',
        desc: '在细腻珊瑚砂槽中精磨黑曜石与玄武刃口，锋利耐水蚀。',
        effectTag: '骨礁工具转化 +10% · 藻木与礁石产出 +15%',
        goalHint: '研究「精磨黑曜刃」全面提速采藻与采礁'
      },
      oral_tradition: {
        name: '光波刻石传承',
        desc: '在热泉议事礁用声波、变色与贝石刻痕记录历法与手艺，确立深海生计传统。',
        effectTag: '解锁热泉议事礁、观潮长老与第一部落理念分岔 · 记事 +15%',
        goalHint: '研究「光波刻石传承」培养观潮长老并抉择传统'
      },
      star_lore: {
        name: '月潮星律',
        desc: '借表层透光观测月相引潮与洋流轮转，精准预判丰汛与深海寒流。',
        effectTag: '观潮长老记事 +15% · 恶劣海流减产减轻 25%',
        goalHint: '研究「月潮星律」提速记事并减轻海流损耗'
      },
      // Act 3 (14)
      watchtower_tech: {
        name: '珊瑚哨戒阵',
        desc: '布设珊瑚礁哨戒阵并派驻守卫，抵御深海掠食者并派海沟探路队。',
        effectTag: '解锁珊瑚哨戒阵、礁阵守卫与海沟探路队',
        goalHint: '研究「珊瑚哨戒阵」建立海底防线与探路队'
      },
      animal_taming: {
        name: '圈养鱼贝',
        desc: '用珊瑚格栅围起天然鱼礁池圈养温顺鱼群与巨贝，稳产贝肉与韧皮。',
        effectTag: '解锁圈养鱼礁（自动产贝肉/韧皮 + 贝限）',
        goalHint: '研究「圈养鱼贝」建造圈养鱼礁'
      },
      irrigation_tech: {
        name: '洋流导流渠',
        desc: '开凿礁石导流沟把富营养洋流引入藻贝田，大幅增产。',
        effectTag: '解锁洋流导流渠（藻贝产出 +18% · 抗贫营养）',
        goalHint: '研究「洋流导流渠」大幅提高藻贝产出'
      },
      weaving: {
        name: '密织海藻甲',
        desc: '将巨藻韧丝与海兽韧筋交叉密织成保暖防流软甲与大网。',
        effectTag: '解锁编藻坊 · 海藻绳网转化 +10% · 寒流保暖士气 +5%',
        goalHint: '研究「密织海藻甲」建造编藻坊扩充工匠'
      },
      tanning_craft: {
        name: '酶渍韧革',
        desc: '以深海矿泥与贝酶反复浸渍海兽韧皮，成革耐压防蚀、保暖柔韧。',
        effectTag: '海兽韧皮产出 +22% · 礁阵守卫战力 +15%',
        goalHint: '研究「酶渍韧革」增产韧皮并加固礁防'
      },
      longhouse_tech: {
        name: '多室珊瑚大穴',
        desc: '以拱形玄武岩梁支撑多层珊瑚洞室，容纳成倍族人安居深海。',
        effectTag: '解锁二阶居所「多室珊瑚大穴」（每座 +5 人口）',
        goalHint: '研究「多室珊瑚大穴」大幅扩充部落人口'
      },
      pottery: {
        name: '热泉胶结石砖',
        desc: '利用海底热泉沉淀的矿质与火山灰胶结硬化成耐压石砖与储罐，全库容 +18%。',
        effectTag: '解锁火山岩砖 · 全基础资源上限 +18%',
        goalHint: '研究「热泉胶结石砖」解锁火山岩砖并扩容'
      },
      reinforced_storage: {
        name: '承压大储洞',
        desc: '用火山岩砖砌衬拱壁、加固储洞与冷流窖，深海库容大幅提升。',
        effectTag: '礁岩储藏洞与冷流储鲜窖的库容加成提升至 1.50 倍',
        goalHint: '研究「承压大储洞」为后期巨碑工程备足库容'
      },
      barter_post: {
        name: '礁湾易货礁',
        desc: '在暖流交汇处设立定期易货礁台，拿富余海产矿石调剂紧缺物资。',
        effectTag: '解锁礁湾易货礁与「礁湾易货」资源调剂',
        goalHint: '研究「礁湾易货礁」互通余缺'
      },
      calendar_art: {
        name: '潮汐星图',
        desc: '在平整玄武壁面雕凿月相潮汐与洋流周期星图，让族群记事更深远。',
        effectTag: '潮汐记事上限 +20% · 观潮长老产出 +20%',
        goalHint: '研究「潮汐星图」大幅提升记事上限与效率'
      },
      trade_tallies: {
        name: '贝筹记账',
        desc: '在穿孔珍珠贝筹与玄武石板上记录礁湾易货与存窖往来，调剂更公允高效。',
        effectTag: '礁湾易货率 +10%（防套利封顶） · 建造队列上限 +1',
        goalHint: '研究「贝筹记账」优化易货并扩充队列'
      },
      totem_rite: {
        name: '潮汐碑铭',
        desc: '竖起刻满族群记忆的潮汐石碑，举行丰潮庆典并确立深海文明风尚。',
        effectTag: '解锁潮汐石碑、丰潮庆典与第二部落理念分岔',
        goalHint: '研究「潮汐碑铭」竖立潮汐石碑并定立部落风尚'
      },
      drum_signals: {
        name: '海螺声讯',
        desc: '以巨螺声波在珊瑚哨阵间远距传讯，海沟探路提速且掠食预警大增。',
        effectTag: '探路速度 +25% · 探路收获 +18% · 袭扰预警 +30%',
        goalHint: '研究「海螺声讯」强化海沟探路与哨戒预警'
      },
      heavy_plow: {
        name: '深泥培藻',
        desc: '用重型玄武耙深翻富矿海底淤泥，让潮汐藻贝田产量再度飞跃。',
        effectTag: '藻贝田产出 +20% · 手动采收藻贝 +30%',
        goalHint: '研究「深泥培藻」确保大海底部落口粮充沛'
      },
      // Act 4 (12)
      prospecting: {
        name: '热泉探矿',
        desc: '顺着海底热泉裂隙寻觅富铜硫化物矿脉，开启铜矿开采。',
        effectTag: '解锁「热泉铜矿」与热泉铜矿口 · 礁石工兼采铜',
        goalHint: '研究「热泉探矿」开采热泉铜矿'
      },
      deep_quarry: {
        name: '玄武深采',
        desc: '沿火山岩壁开凿阶梯作业台与导槽，深采富矿岩层、大幅提高礁铜收益。',
        effectTag: '礁石工兼采铜 +40% · 矿崖排险与敲礁 +25%',
        goalHint: '研究「玄武深采」提升采铜与采礁收益'
      },
      timber_bracing: {
        name: '拱石承压',
        desc: '用互锁玄武拱石加固深层矿口与大跨储洞，铜矿稳产且全洞扩容。',
        effectTag: '热泉铜矿口产出 +30% · 全基础资源上限 +12%',
        goalHint: '研究「拱石承压」拉高铜矿产出与全库容'
      },
      charcoal_fuel: {
        name: '深泉引流',
        desc: '以密闭岩管将深海超高温热泉汇聚导流，提供稳定持续的冶炼热源。',
        effectTag: '火山岩砖转化 +10% · 热泉铜矿产出 +15%',
        goalHint: '研究「深泉引流」为高温熔铸汇聚热源'
      },
      ore_washing: {
        name: '涡流选矿',
        desc: '借导流涡槽按比重分选热泉富铜矿砂，让每批熔铸铜矿纯度与产量大增。',
        effectTag: '热泉铜矿总产出 +20% · 铜矿上限 +18%',
        goalHint: '研究「涡流选矿」提纯增产热泉铜矿'
      },
      megalith_plan: {
        name: '潮汐巨碑筹建',
        desc: '动员全族测绘深海潮轴、平整巨基，启动跨越数代人的四阶「潮汐玄武巨碑」大工程！',
        effectTag: '开启四阶奇观「潮汐玄武巨碑」分段施工',
        goalHint: '研究「潮汐巨碑筹建」启动四阶深海巨碑工程'
      },
      roller_sledges: {
        name: '浮囊曳运',
        desc: '结扎巨藻浮囊与玄武滑轨曳运巨型碑石，大幅加速深海巨碑施工与礁材运载。',
        effectTag: '巨碑各阶造价额外 -8% · 礁石与藻木产出 +12%',
        goalHint: '研究「浮囊曳运」降低巨碑耗材并提速礁藻'
      },
      bellows_draft: {
        name: '虹吸增压流',
        desc: '用海兽韧囊与窄口岩管构成虹吸增压水流，把过热泉流精准压入熔铸腔。',
        effectTag: '自动工匠打造速度 +25% · 热泉炼铜必备前置',
        goalHint: '研究「虹吸增压流」攻克深海增压提温难题'
      },
      stone_masonry: {
        name: '礁石精砌',
        desc: '以互锁榫槽与热泉矿物灰浆精砌巨型玄武构件，显著节省巨碑与营建耗材。',
        effectTag: '巨碑各阶造价 -15% · 建筑涨价指数 -0.01',
        goalHint: '研究「礁石精砌」降低巨碑与建筑成本'
      },
      copper_tools: {
        name: '锻压海铜具',
        desc: '将热泉富铜块反复冷热锻压成型，制出耐海水腐蚀的锋利铜刃。',
        effectTag: '全手工转化 +15% · 贝/藻/礁石产出 +15%',
        goalHint: '研究「锻压海铜具」让深海生产力跃升'
      },
      bronze_smelt: {
        name: '热泉裂隙炼铜',
        desc: '扣在超高温海底热泉裂隙上的封闭玄武岩熔铸室，可稳定提纯赤铜锭！',
        effectTag: '解锁热泉熔铸室（铜产 +15% · 岩砖 +6%）',
        goalHint: '研究「热泉裂隙炼铜」并建造热泉熔铸室'
      },
      dawn_of_bronze: {
        name: '裂隙青铜曙光',
        desc: '在璀璨落成的潮汐玄武巨碑见证下，将伴生锡矿融入赤铜铸出首批深海青铜器——石器时代圆满落幕！',
        effectTag: '完成第 1 时代收官仪式 · 导出青铜传承档案',
        goalHint: '建好热泉熔铸室并完工 4/4 巨碑后，研究「裂隙青铜曙光」迈向青铜时代！'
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
      wonderName: isAquatic ? WONDER_INFO.oceanName : WONDER_INFO.landName,
      wonderSubtitle: isAquatic ? WONDER_INFO.oceanSubtitle : WONDER_INFO.landSubtitle,
      barterTitle: isAquatic ? '礁湾易货 · 资源调剂' : '易物市集 · 资源调剂',
      barterDesc: isAquatic ? '在礁湾易货礁以富余资源调换紧缺材料' : '在易物市集以富余资源调换紧缺材料',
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

  function getScoutDisplay(mission, profile) {
    if (!mission) return { name: '', desc: '' };
    const isAq = !!(profile && profile.isAquatic);
    return {
      name: (isAq && mission.oceanName) || mission.name,
      desc: (isAq && mission.oceanDesc) || mission.desc
    };
  }

  function getDoctrineDisplay(fork, profile) {
    if (!fork) return null;
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: fork.id,
      tier: fork.tier,
      unlockTech: fork.unlockTech,
      title: (isAq && fork.oceanTitle) || fork.title,
      subtitle: (isAq && fork.oceanSubtitle) || fork.subtitle,
      choices: (fork.choices || []).map(c => ({
        id: c.id,
        name: (isAq && c.oceanName) || c.name,
        shortTag: (isAq && c.oceanShortTag) || c.shortTag,
        desc: (isAq && c.oceanDesc) || c.desc,
        effect: (isAq && c.oceanEffect) || c.effect
      }))
    };
  }

  function getEventDisplay(ev, profile) {
    if (!ev) return null;
    const isAq = !!(profile && profile.isAquatic);
    return {
      id: ev.id,
      title: (isAq && ev.oceanTitle) || ev.title,
      tag: (isAq && ev.oceanTag) || ev.tag,
      desc: (isAq && ev.oceanDesc) || ev.desc,
      choices: (ev.choices || []).map(c => ({
        id: c.id,
        label: (isAq && c.oceanLabel) || c.label,
        desc: (isAq && c.oceanDesc) || c.desc,
        cost: c.cost || null,
        effect: c.effect || {}
      }))
    };
  }

  function getSeasonChip(season, profile) {
    if (!season) return '';
    return (profile && profile.isAquatic && season.oceanChip) ? season.oceanChip : (season.chip || season.name);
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
      lowLightProdMult: 1.0,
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
        mods.buildCostMult *= 0.96;
        mods.terrainPenaltyImmune = true;
        pushFx('类群共性', genus.sharedTrait.name, '打造效率 +12%、建造省 4%，免疫不利地形减产', 'pos');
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
        mods.stoneBuildCostMult *= 0.88;
        mods.raidWarnMult *= 2.0;
        pushFx('类群共性', genus.sharedTrait.name, '建筑石料花费 -12%，猛兽袭扰预警时间翻倍', 'pos');
        break;
      case 'insectoid':
        mods.costScaleDelta -= 0.01;
        mods.overcrowdMoralePenaltyMult *= 0.5;
        pushFx('类群共性', genus.sharedTrait.name, '建筑涨价指数 -0.01，高人口士气损耗减半', 'pos');
        break;
      case 'aquatic_symbiotic':
        mods.huntMult *= 1.20;
        mods.craftMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '海流捕捞 +20%、手工合成 +12%，水下不受浊流与湿气士气惩罚', 'pos');
        break;
      case 'amphibian':
        mods.huntMult *= 1.12;
        mods.gatherClickMult *= 1.12;
        pushFx('类群共性', genus.sharedTrait.name, '渔猎 +12%，手动采集 +12%，水陆自如', 'pos');
        break;
      case 'plant':
        mods.foodConsumeMult *= 0.78;
        mods.scoutSpeedMult *= 0.85;
        mods.sappyStoneRate += 0.08;
        pushFx('类群共性', genus.sharedTrait.name, '口粮需求 -22%，根系琥珀微幅产石；探路速度 -15%', 'pos');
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
        mods.techCostMult *= 0.94;
        mods.buildCostMult *= 0.96;
        mods.allProdMult *= 1.03;
        mods.moraleBonus += 3;
        mods.guardPowerMult *= 0.90;
        pushFx('种族优点', '善于创造', '科技花费 -6%，建筑造价 -4%', 'pos');
        pushFx('种族优点', '适应力强', '全产出 +3%，基础士气 +3%', 'pos');
        pushFx('种族短板', '想法太多', '守卫战力 -10%', 'neg');
        break;
      case 'homo_borealis':
        mods.winterPenaltyMult *= 0.50;
        mods.quarryMult *= 1.20;
        mods.huntMult *= 1.20;
        mods.toolsCraftMult *= 1.15;
        mods.foodConsumeMult *= 1.15;
        pushFx('种族优点', '耐寒体格', '冬季减产减半，采石与渔猎 +20%', 'pos');
        pushFx('种族优点', '打磨老手', '石器骨具打造 +15%', 'pos');
        pushFx('种族短板', '饭量大', '全族口粮消耗 +15%', 'neg');
        break;
      case 'lupine':
        mods.huntMult *= 1.22;
        mods.guardPowerMult *= 1.25;
        mods.scoutSpeedMult *= 1.20;
        mods.farmMult *= 0.80;
        mods.idleAutoHunt = true;
        pushFx('种族优点', '狼群围猎', '渔猎 +22%、守卫战力 +25%，闲置人口自动出外打猎', 'pos');
        pushFx('种族优点', '长途奔袭', '探路队速度 +20%', 'pos');
        pushFx('种族短板', '只爱吃肉', '农耕类产出 -20%', 'neg');
        break;
      case 'felid':
        mods.lowLightProdMult *= 1.18;
        mods.nightProdMult *= 1.18;
        mods.huntMult *= 1.15;
        mods.craftMult *= 1.12;
        mods.knowledgeMult *= 1.12;
        mods.lumberMult *= 0.88;
        mods.quarryMult *= 0.88;
        pushFx('种族优点', '寒冬微光敏锐', '冬季与暴雨/风雪微光环境下全产出 +18%，渔猎 +15%', 'pos');
        pushFx('种族优点', '手巧好奇', '手工打造与知识产出 +12%', 'pos');
        pushFx('种族短板', '不爱苦力', '伐木与采石速度 -12%', 'neg');
        break;
      case 'gecko':
        mods.raidLossMult *= 0.65;
        mods.quarryMult *= 1.14;
        mods.craftMult *= 1.15;
        mods.winterPenaltyMult *= 1.45;
        mods.summerProdBonus += 0.10;
        pushFx('种族优点', '变色伪装', '遭袭资源与人员损失 -35%', 'pos');
        pushFx('种族优点', '飞檐走壁', '采石 +14%，手工效率 +15%', 'pos');
        pushFx('种族短板', '冷血怕冻', '冬季额外减产（夏季炎热反增 +10%）', 'neg');
        break;
      case 'tortoisan':
        mods.raidLossMult *= 0.55;
        mods.capMult *= 1.20;
        mods.knowledgeMult *= 1.15;
        mods.popGrowthMult *= 0.85;
        mods.queueSpeedMult *= 0.85;
        pushFx('种族优点', '厚重龟壳', '遭袭损失 -45%，全仓库上限 +20%', 'pos');
        pushFx('种族优点', '长寿积累', '知识产出 +15%', 'pos');
        pushFx('种族短板', '慢性子', '人口增长与队列执行 -15%', 'neg');
        break;
      case 'corvid':
        mods.knowledgeCapMult *= 1.16;
        mods.knowledgeMult *= 1.12;
        mods.spoilageMult *= 0.50;
        mods.craftMult *= 1.14;
        mods.allProdMult *= 1.03;
        mods.raidLossMult *= 1.18;
        pushFx('种族优点', '爱攒余粮', '知识上限 +16%、知识产出 +12%，粮仓腐败减半', 'pos');
        pushFx('种族优点', '巧嘴造物', '工匠打造效率 +14%，全局协作 +3%', 'pos');
        pushFx('种族短板', '骨头较脆', '遭袭损失 +18%', 'neg');
        break;
      case 'pterosaur':
        mods.huntMult *= 1.22;
        mods.scoutMult *= 1.22;
        mods.allProdMult *= 1.04;
        mods.moraleBonus += 4;
        mods.copperMult *= 0.82;
        mods.quarryMult *= 0.88;
        pushFx('种族优点', '乘风滑翔', '渔猎与探路收获 +22%', 'pos');
        pushFx('种族优点', '高氧肺活量', '全局产出 +4%，士气 +4%', 'pos');
        pushFx('种族短板', '怕钻山洞', '采石 -12%，采铜 -18%', 'neg');
        break;
      case 'antid':
        mods.popGrowthMult *= 1.35;
        mods.quarryMult *= 1.20;
        mods.farmMult *= 1.14;
        mods.buildCostMult *= 0.95;
        mods.techCostMult *= 1.12;
        pushFx('种族优点', '极速繁殖', '人口增长速度 +35%', 'pos');
        pushFx('种族优点', '擅长挖洞', '采石 +20%、产粮 +14%、造价 -5%', 'pos');
        pushFx('种族短板', '按部就班', '科技研究花费 +12%', 'neg');
        break;
      case 'mantis':
        mods.toolsCraftMult *= 1.22;
        mods.huntMult *= 1.22;
        mods.raidLootMult *= 1.30;
        mods.scoutMult *= 1.18;
        mods.housingCapMult *= 0.88;
        pushFx('种族优点', '快刀前肢', '石器打造与渔猎 +22%', 'pos');
        pushFx('种族优点', '以战养战', '击退袭扰战利品 +30%，探路收获 +18%', 'pos');
        pushFx('种族短板', '独来独往', '住房人口上限 -12%（最少保留基础 2 位）', 'neg');
        break;
      case 'octigoran':
        mods.queueCapBonus = Math.max(mods.queueCapBonus, 2);
        mods.craftMult *= 1.20;
        mods.knowledgeMult *= 1.12;
        mods.fireSmeltCostMult *= 1.12;
        pushFx('种族优点', '八腕多开', '建造队列上限 +2，手工效率 +20%', 'pos');
        pushFx('种族优点', '变色交流', '潮汐记事产出 +12%', 'pos');
        pushFx('种族短板', '离不开水', '水下高温熔炼与热泉加工多花 12%', 'neg');
        break;
      case 'chlorosalamander':
        mods.sunnyFoodConsumeMult *= 0.72;
        mods.raidLossMult *= 0.60;
        mods.cloudyRainProdMult *= 0.85;
        pushFx('种族优点', '晒太阳顶饿', '晴朗天气口粮消耗 -28%', 'pos');
        pushFx('种族优点', '断肢再生', '遭袭人员与物资损失 -40%', 'pos');
        pushFx('种族短板', '怕阴雨天', '阴雨或风雪天产出 -15%', 'neg');
        break;
      case 'teuthid':
        mods.lowLightProdMult *= 1.12;
        mods.nightProdMult *= 1.12;
        mods.knowledgeMult *= 1.15;
        mods.huntMult *= 1.18;
        mods.guardPowerMult *= 1.20;
        mods.raidLossMult *= 1.20;
        pushFx('种族优点', '寒流微光交流', '冬季寒流与海底浊流微光下全产出 +12%，潮汐记事 +15%', 'pos');
        pushFx('种族优点', '成群结队', '集体捕捞 +18%、守礁战力 +20%', 'pos');
        pushFx('种族短板', '身子软', '遭袭损失 +20%', 'neg');
        break;
      case 'carcinid':
        mods.raidLossMult *= 0.65;
        mods.guardPowerMult *= 1.18;
        mods.buildCostMult *= 0.94;
        mods.huntMult *= 1.18;
        mods.scoutSpeedMult *= 0.85;
        pushFx('种族优点', '重甲护身', '遭袭损失 -35%，守礁战力 +18%', 'pos');
        pushFx('种族优点', '潮汐筑巢', '建造省 6%，洋流捕捞 +18%', 'pos');
        pushFx('种族短板', '横着走路', '探路队行进速度 -15%', 'neg');
        break;
      case 'arachnid':
        mods.ropeCraftMult *= 1.22;
        mods.craftMult *= 1.10;
        mods.huntMult *= 1.18;
        mods.winterPenaltyMult *= 1.35;
        pushFx('种族优点', '丝线巧手', '绳网织物效率 +22%，全局手工 +10%', 'pos');
        pushFx('种族优点', '耐心伏击', '陷阱渔猎收获 +18%', 'pos');
        pushFx('种族短板', '怕冷', '冬季减产额外加重', 'neg');
        break;
      case 'cetacean':
        mods.knowledgeMult *= 1.15;
        mods.huntMult *= 1.22;
        mods.scoutMult *= 1.18;
        mods.lumberMult *= 0.78;
        mods.quarryMult *= 0.78;
        pushFx('种族优点', '远距歌声', '潮汐记事产出 +15%', 'pos');
        pushFx('种族优点', '大海为家', '深海捕鱼 +22%，探路收获 +18%', 'pos');
        pushFx('种族短板', '上不了岸', '采藻与采掘礁石效率 -22%', 'neg');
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
        mods.capMult *= 1.15;
        mods.sappyStoneRate += 0.14;
        mods.knowledgeMult *= 1.18;
        mods.popGrowthMult *= 0.75;
        pushFx('种族优点', '根系连网', '全仓库上限 +15%，根系树液附带稳定石料', 'pos');
        pushFx('种族优点', '活得极久', '知识产出 +18%', 'pos');
        pushFx('种族短板', '长得太慢', '人口增长速度 -25%', 'neg');
        break;
      case 'cactoid':
        mods.droughtFoodConsumeMult *= 0.65;
        mods.raidLossMult *= 0.70;
        mods.rainProdMult *= 0.82;
        pushFx('种族优点', '储水', '干旱天气口粮消耗 -35%', 'pos');
        pushFx('种族优点', '刺甲', '遭袭损失 -30%', 'pos');
        pushFx('种族短板', '怕涝', '降雨与暴雨天产出 -18%', 'neg');
        break;
      case 'dionaean':
        mods.huntMult *= 1.18;
        mods.guardPowerMult *= 1.20;
        mods.foodMult *= 1.12;
        mods.scoutSpeedMult *= 0.70;
        pushFx('种族优点', '电信号', '伏击渔猎 +18%、守家战力 +20%', 'pos');
        pushFx('种族优点', '捕食补给', '全食物产出 +12%', 'pos');
        pushFx('种族短板', '扎根不动', '外出探路速度 -30%', 'neg');
        break;
      case 'lichenoid':
        mods.winterImmune = true;
        mods.droughtImmune = true;
        mods.quarryMult *= 1.18;
        mods.stoneToFoodBonus = true;
        mods.popGrowthMult *= 0.75;
        pushFx('种族优点', '耐寒耐旱', '冬季与干旱完全不减产', 'pos');
        pushFx('种族优点', '溶石成土', '采石 +18%，石工顺带化岩肥土产粮', 'pos');
        pushFx('种族短板', '长得极慢', '人口增长速度 -25%', 'neg');
        break;
      case 'mycelial':
        mods.knowledgeMult *= 1.15;
        mods.allProdMult *= 1.03;
        mods.spoilageMult *= 0.70;
        mods.compostMult *= 1.20;
        mods.sunnyDayProdMult *= 0.84;
        pushFx('种族优点', '全身相连', '知识 +15%，全局协作 +3%', 'pos');
        pushFx('种族优点', '分解万物', '堆肥产粮 +20%，腐败额外 -30%', 'pos');
        pushFx('种族短板', '喜阴避日', '晴朗强光期产出 -16%（阴雨与寒冬微光期正常）', 'neg');
        break;
      case 'agaric':
        mods.popGrowthMult *= 1.28;
        mods.scoutSpeedMult *= 1.15;
        mods.compostMult *= 1.15;
        mods.foodMult *= 1.12;
        mods.knowledgeMult *= 0.85;
        pushFx('种族优点', '孢子云', '人口增长 +28%，探路扩张 +15%', 'pos');
        pushFx('种族优点', '分解一切', '堆肥 +15%，食物总产 +12%', 'pos');
        pushFx('种族短板', '不耐久', '知识积累 -15%', 'neg');
        break;
    }

    // ----- C. 6 大初始地形 -----
    const applyHabPenalty = !mods.terrainPenaltyImmune;
    const isAq = SHARED.isAquaticSpecies(sp.id);
    switch (hab.id) {
      case 'valley':
        mods.farmMult *= 1.15;
        mods.buildCostMult *= 0.96;
        pushFx('落脚地形', hab.name, isAq ? '藻贝与食源产出 +15%，营建造价 -4%' : '农田与食源产出 +15%，建村造价 -4%', 'env');
        break;
      case 'coastal':
        mods.huntMult *= 1.12;
        mods.copperMult *= 1.10;
        if (applyHabPenalty) mods.fursMult *= 0.95;
        pushFx('落脚地形', hab.name, `捕捞 +12%、沿岸矿石 +10%${applyHabPenalty ? (isAq ? '；海兽韧皮 -5%' : '；毛皮 -5%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'highland':
        mods.copperMult *= 1.15;
        mods.quarryMult *= 1.12;
        if (applyHabPenalty) mods.farmMult *= 0.90;
        pushFx('落脚地形', hab.name, `${isAq ? '热泉铜矿 +15%、采礁 +12%' : '铜矿 +15%、采石 +12%'}${applyHabPenalty ? (isAq ? '；藻贝 -10%' : '；农产 -10%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'savanna':
        mods.huntMult *= 1.15;
        mods.farmMult *= 1.10;
        if (applyHabPenalty) mods.lumberMult *= 0.82;
        pushFx('落脚地形', hab.name, `${isAq ? '捕捞 +15%、藻贝 +10%' : '狩猎 +15%、农产 +10%'}${applyHabPenalty ? (isAq ? '；采藻 -18%' : '；伐木 -18%') : '（双手灵巧免疫减益）'}`, 'env');
        break;
      case 'taiga':
        mods.popGrowthMult *= 1.20;
        mods.lumberMult *= 1.12;
        mods.winterExtraCold = applyHabPenalty;
        pushFx('落脚地形', hab.name, isAq ? '人口增长 +20%、采藻 +12%（寒流更长）' : '人口增长 +20%、伐木 +12%（寒季更长）', 'env');
        break;
      case 'desert':
        mods.quarryMult *= 1.18;
        mods.droughtChanceBonus += 0.25;
        if (applyHabPenalty) mods.lumberMult *= 0.78;
        if (sp.id === 'octigoran') mods.buildCostMult *= 1.08;
        pushFx('落脚地形', hab.name, `${isAq ? '采礁 +18%' : '采石 +18%'}${applyHabPenalty ? (isAq ? '；藻林稀疏 -22%' : '；树少伐木 -22%') : '（双手灵巧免疫减益）'}，${isAq ? '偶发贫营养期' : '偶发干旱'}`, 'env');
        break;
    }

    // ----- D. 史前早期印记（4 项） -----
    if (imprintIds.includes('fluid_membrane')) {
      mods.allProdMult *= 1.03;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '柔软薄皮', '全局采集产出 +3%，手动采集 +12%', 'pos');
    }
    if (imprintIds.includes('silicate_wall')) {
      mods.capMult *= 1.10;
      mods.raidLossMult *= 0.85;
      pushFx('史前印记', '坚硬外壳', '全仓库上限 +10%，遭袭损失 -15%', 'pos');
    }
    if (imprintIds.includes('chemosynthesis')) {
      mods.winterImmune = true;
      mods.quarryMult *= 1.08;
      mods.copperMult *= 1.10;
      pushFx('史前印记', '化能合成', isAq ? '深海寒流不减产，采礁 +8%、热泉铜矿 +10%' : '冬季严寒不减产，采石 +8%、铜矿 +10%', 'pos');
    }
    if (imprintIds.includes('heterotrophy')) {
      mods.huntMult *= 1.12;
      mods.scoutMult *= 1.12;
      mods.gatherClickMult *= 1.12;
      pushFx('史前印记', '异养吞食', '渔猎与探路收益 +12%，手动采集 +12%', 'pos');
    }

    // ----- E. 史前渡劫韧性 -----
    if (crises.length > 0) {
      const mBonus = Math.min(4, crises.length * 2);
      mods.moraleBonus += mBonus;
      pushFx('史前历练', `熬过 ${crises.length} 场大危机`, `远古血脉的坚韧：基础士气 +${mBonus}%`, 'env');
    }

    // Evolve 建筑平面折扣下限保护（最高合计约 -10%）
    mods.buildCostMult = Math.max(0.90, mods.buildCostMult);

    return mods;
  }

  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));
  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));
  const BARTER_BY_ID = Object.fromEntries(BARTER_TRADES.map(t => [t.id, t]));
  const DOCTRINE_BY_ID = Object.fromEntries(DOCTRINES.map(d => [d.id, d]));
  const EVENT_BY_ID = Object.fromEntries(DILEMMA_EVENTS.map(e => [e.id, e]));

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
    ACT_META,
    TECHS,
    TECH_BY_ID,
    WONDER_INFO,
    WONDER_STAGES,
    BARTER_TRADES,
    BARTER_BY_ID,
    DOCTRINES,
    DOCTRINE_BY_ID,
    DILEMMA_EVENTS,
    EVENT_BY_ID,
    DAYS_PER_SEASON,
    SEASON_DURATION_SECONDS,
    SECONDS_PER_DAY,
    SEASONS,
    WEATHERS,
    SCOUT_MISSIONS,
    RAID_TEMPLATES,
    getTribeProfile,
    getTechDisplay,
    getWonderStageDisplay,
    getScoutDisplay,
    getDoctrineDisplay,
    getEventDisplay,
    getSeasonChip,
    computeTraitModifiers,
    isZoneUnlocked,
    getZoneDisplayName,
    getZoneUnlockInfo
  };
})();
