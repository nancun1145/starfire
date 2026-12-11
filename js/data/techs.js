// 星火 Sim Core V2 · 89 项连贯历史科技树（Era 1 28项 + Era 2 31项 + Era 3 30项）
// 根治原版 2 大体验断崖：① imperial_academy 知识门槛由 6,350 降至 3,600（6–7 座书库自然过关）；
// ② 铁器科技总精钢由 26,500 平衡至 ~7,800（配合可选奇观 4,600 合计 ~12,400，零死发呆断崖）。
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.techs = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const TECHS = [
    // =========================================================================
    // ERA 1 · 石器时代（28 项：Act 1 8项 + Act 2 10项 + Act 3 10项）
    // =========================================================================
    // Act 1
    {
      id: 'club', era: 1, act: 1, prereqs: [], cost: { lumber: 10 },
      name: '奥杜威打制石器', oceanName: '深礁骨刃打制',
      effectTag: '手动采食/采木 +50% · 开辟河岸猎场', oceanEffectTag: '手动采藻/割木 +50% · 开辟洋流海沟'
    },
    {
      id: 'bone_tools', era: 1, act: 1, prereqs: ['club'], cost: { food: 22, lumber: 26 },
      name: '阿舍利手斧与骨器', oceanName: '黑曜贝斧与骨器',
      effectTag: '解锁石料 · 手动采集 +25% · 开辟矿崖石场', oceanEffectTag: '解锁玄武礁石 · 手动采集 +25% · 开辟玄武岩崖'
    },
    {
      id: 'fire', era: 1, act: 1, prereqs: ['bone_tools'], cost: { lumber: 44, stone: 30 }, fireRelated: true,
      name: '可控用火与火塘', oceanName: '热泉温槽导引',
      effectTag: '基础士气 +6% · 口粮消耗 -10%', oceanEffectTag: '基础士气 +6% · 藻贝消耗 -10%'
    },
    {
      id: 'shelter', era: 1, act: 1, prereqs: ['bone_tools'], cost: { lumber: 46, stone: 34 },
      name: '新石器定居茅舍', oceanName: '浅礁定居岩穴',
      effectTag: '解锁简易窝棚 (+2 人口上限)', oceanEffectTag: '解锁浅礁居穴 (+2 人口上限)'
    },
    {
      id: 'basketry', era: 1, act: 1, prereqs: ['shelter'], cost: { food: 54, lumber: 62, stone: 40 },
      name: '绳纹编篮储食', oceanName: '巨藻编囊储鲜',
      effectTag: '粮/木/石基础上限 +35 · 手动采集 +25%', oceanEffectTag: '藻/韧木/礁石上限 +35 · 手动采集 +25%'
    },
    {
      id: 'herbalism', era: 1, act: 1, prereqs: ['shelter'], cost: { food: 60, lumber: 50, stone: 32 },
      name: '本草草药辨识', oceanName: '共生药藻辨识',
      effectTag: '人口增长速度 +15%', oceanEffectTag: '族群繁衍速度 +15%'
    },
    {
      id: 'sundial', era: 1, act: 1, prereqs: ['fire', 'shelter'], cost: { lumber: 72, stone: 76 },
      name: '巨石日晷与回归年', oceanName: '潮汐石标与大潮历',
      effectTag: '解锁知识 (+0.38/s 基础观星)', oceanEffectTag: '解锁潮汐铭典 (+0.38/s 基础观测)'
    },
    {
      id: 'farming', era: 1, act: 1, prereqs: ['shelter', 'basketry'], cost: { food: 58, lumber: 68, stone: 44 },
      name: '新月沃地原始农耕', oceanName: '潮坪巨藻贝类养殖',
      effectTag: '解锁开垦农田 · 农夫基础效率跃升 · 开辟农田区', oceanEffectTag: '解锁潮汐藻贝田 · 藻农效率跃升 · 开辟潮汐礁坪'
    },

    // Act 2
    {
      id: 'stone_axe', era: 1, act: 2, prereqs: ['shelter'], cost: { lumber: 60, stone: 54 },
      name: '新石器磨制石斧', oceanName: '深海磨制玄武刃',
      effectTag: '解锁林木工与伐木营地', oceanEffectTag: '解锁巨藻采工与采割棚'
    },
    {
      id: 'quarrying', era: 1, act: 2, prereqs: ['bone_tools', 'shelter'], cost: { lumber: 64, stone: 64 },
      name: '燧石与黑曜石采掘', oceanName: '裂礁玄武黑曜采掘',
      effectTag: '解锁石工与采石坑', oceanEffectTag: '解锁采礁工与采礁坑'
    },
    {
      id: 'storage', era: 1, act: 2, prereqs: ['sundial', 'farming'], cost: { lumber: 112, stone: 100, knowledge: 40 },
      name: '干栏式仓储棚屋', oceanName: '冷流礁窖与珊瑚储洞',
      effectTag: '解锁架空粮仓与储物棚', oceanEffectTag: '解锁冷流储鲜窖与珊瑚储洞'
    },
    {
      id: 'drying_smoke', era: 1, act: 2, prereqs: ['fire', 'storage'], cost: { food: 110, lumber: 95, knowledge: 54 },
      name: '烟熏腊藏与备冬', oceanName: '冷流盐封储鲜法',
      effectTag: '解锁「耐储干粮」与鲜食/备冬分配滑块（真菌为菌床堆肥）',
      oceanEffectTag: '解锁「盐封鲜储」与保鲜/封藏分配滑块（真菌为礁床堆肥）'
    },
    {
      id: 'cordage', era: 1, act: 2, prereqs: ['farming', 'stone_axe'], cost: { food: 92, lumber: 105, knowledge: 48 },
      name: '麻绳结网工艺', oceanName: '巨藻绞绳结网术',
      effectTag: '解锁毛皮、绳网织物与渔猎营棚', oceanEffectTag: '解锁海兽韧皮、海藻绳网与洋流捕捞站'
    },
    {
      id: 'oral_tradition', era: 1, act: 2, prereqs: ['sundial'], cost: { food: 98, stone: 102, knowledge: 66 },
      name: '部落口述史诗', oceanName: '深海声纹史诗记事',
      effectTag: '解锁长老火塘与学者 · 启迪石器理念 ①', oceanEffectTag: '解锁热泉议事礁与学者 · 启迪石器理念 ①'
    },
    {
      id: 'workshop_tech', era: 1, act: 2, prereqs: ['quarrying', 'cordage'], cost: { lumber: 150, stone: 145, knowledge: 88 },
      name: '专业化器作工坊', oceanName: '深海专业礁石工室',
      effectTag: '解锁石器工坊、百工匠师与石器骨具', oceanEffectTag: '解锁礁石工坊、深海工匠与骨礁工具'
    },
    {
      id: 'pottery', era: 1, act: 2, prereqs: ['fire', 'workshop_tech'], cost: { stone: 175, lumber: 135, knowledge: 115 }, fireRelated: true,
      name: '快轮制陶与彩陶', oceanName: '热泉矿泥高压压坯',
      effectTag: '解锁陶砖石坯制造', oceanEffectTag: '解锁礁泥石坯压制'
    },
    {
      id: 'weaving', era: 1, act: 2, prereqs: ['cordage', 'workshop_tech'], cost: { lumber: 150, furs: 72, fabric: 6, knowledge: 128 },
      name: '原始纺轮与亚麻织布', oceanName: '深海纺轮与藻丝密织',
      effectTag: '解锁织布坊 · 织物转化 +6%', oceanEffectTag: '解锁藻网织室 · 藻网转化 +6%'
    },
    {
      id: 'watchtower_tech', era: 1, act: 2, prereqs: ['cordage', 'stone_axe'], cost: { lumber: 160, stone: 120, fabric: 6, knowledge: 118 },
      name: '部落木栅哨望台', oceanName: '浅礁珊瑚哨望阵',
      effectTag: '解锁木栅哨塔、部落守卫与探路队', oceanEffectTag: '解锁珊瑚哨塔、珊瑚守卫与海沟探路'
    },

    // Act 3
    {
      id: 'animal_taming', era: 1, act: 3, prereqs: ['farming', 'cordage'], cost: { food: 220, lumber: 175, fabric: 6, knowledge: 165 },
      name: '新石器家畜驯化', oceanName: '温顺海兽与巨贝驯养',
      effectTag: '解锁驯化畜栏（稳产粮与毛皮）', oceanEffectTag: '解锁深海养殖栏（稳产藻贝与韧皮）'
    },
    {
      id: 'irrigation_tech', era: 1, act: 3, prereqs: ['farming', 'workshop_tech'], cost: { stone: 215, lumber: 175, tools: 6, knowledge: 185 },
      name: '两河引水沟渠', oceanName: '深海暖流导引槽渠',
      effectTag: '解锁灌溉水渠（食源 +15% · 抗旱）', oceanEffectTag: '解锁洋流导流渠（藻贝 +15% · 抗贫流）'
    },
    {
      id: 'longhouse_tech', era: 1, act: 3, prereqs: ['storage', 'workshop_tech'], cost: { lumber: 255, stone: 220, tools: 7, fabric: 6, knowledge: 215 },
      name: '新石器木石长屋', oceanName: '多室玄武珊瑚大穴',
      effectTag: '解锁木石长屋 (+5 人口 · 士气 +2%)', oceanEffectTag: '解锁珊瑚大穴 (+5 人口 · 士气 +2%)'
    },
    {
      id: 'totem_rite', era: 1, act: 3, prereqs: ['oral_tradition', 'pottery'], cost: { stone: 250, lumber: 200, masonry: 7, knowledge: 240 },
      name: '巨石历法祭礼', oceanName: '潮汐圣碑共振礼制',
      effectTag: '解锁图腾广场与庆典 · 启迪石器理念 ②', oceanEffectTag: '解锁圣石礁台与盛典 · 启迪石器理念 ②'
    },
    {
      id: 'barter_post', era: 1, act: 3, prereqs: ['pottery', 'weaving'], cost: { lumber: 270, stone: 245, masonry: 8, fabric: 7, knowledge: 275 },
      name: '黑曜石易物集市', oceanName: '浅礁黑曜易货台',
      effectTag: '解锁易物市集与以物易物调剂', oceanEffectTag: '解锁浅礁易货台与余缺互换'
    },
    {
      id: 'prospecting', era: 1, act: 3, prereqs: ['quarrying', 'workshop_tech', 'oral_tradition'], cost: { stone: 315, lumber: 240, tools: 9, knowledge: 345 },
      name: '天然红铜冷锻与退火', oceanName: '热泉自然铜冷锻工艺',
      effectTag: '解锁铜矿、金属矿工与露天铜矿', oceanEffectTag: '解锁热泉铜矿、热泉矿员与热泉铜矿口'
    },
    {
      id: 'megalith_plan', era: 1, act: 3, prereqs: ['totem_rite', 'prospecting'], cost: { stone: 290, lumber: 220, masonry: 9, tools: 8, knowledge: 360 }, optionalWonder: true,
      name: '巨石阵星轨蓝图', oceanName: '潮汐玄武巨碑蓝图',
      effectTag: '开启可选 4 阶奇观「巨石星阵」', oceanEffectTag: '开启可选 4 阶奇观「潮汐玄武巨碑」'
    },
    {
      id: 'high_kiln', era: 1, act: 3, prereqs: ['pottery', 'prospecting'], cost: { stone: 390, copper: 175, masonry: 12, tools: 10, knowledge: 470 }, fireRelated: true,
      name: '孔雀石高温陶窑还原', oceanName: '热泉富铜高压熔腔',
      effectTag: '解锁高温陶窑（铜产 +14% · 晋升青铜必备）', oceanEffectTag: '解锁热泉高温腔（铜产 +14% · 晋升青铜必备）'
    },
    {
      id: 'alloy_ratio_trials', era: 1, act: 3, prereqs: ['high_kiln'], cost: { stone: 500, copper: 265, masonry: 15, tools: 13, knowledge: 590 }, fireRelated: true,
      name: '砷铜与锡铜配比试炼', oceanName: '深海铜锡合金配比试炼',
      effectTag: '铜矿产出 +10% · 工具与砌材转化 +6%', oceanEffectTag: '热泉铜产 +10% · 礁具与石坯转化 +6%'
    },
    {
      id: 'dawn_of_bronze', era: 1, act: 3, prereqs: ['high_kiln', 'alloy_ratio_trials'],
      cost: { stone: 620, copper: 350, masonry: 20, tools: 16, knowledge: 720 },
      extraReq: { buildings: { smelter: 1, metal_mine: 1 } }, promotesToEra: 2,
      name: '合范铸铜 · 青铜时代黎明', oceanName: '热泉合铸 · 深海青铜黎明',
      effectTag: '文明原地晋升第 2 时代·青铜时代！', oceanEffectTag: '海国原地晋升第 2 时代·深海青铜时代！'
    },

    // =========================================================================
    // ERA 2 · 青铜时代（31 项：Act 1 9项 + Act 2 10项 + Act 3 12项）
    // =========================================================================
    // Act 1
    {
      id: 'tin_prospecting', era: 2, act: 1, prereqs: ['dawn_of_bronze'], cost: { stone: 440, copper: 240, tools: 16, knowledge: 640 },
      name: '锡石矿脉勘探', oceanName: '海岭锡砂勘探',
      effectTag: '解锁锡矿 · 露天铜矿原地升级为铜锡双矿井 (T2)', oceanEffectTag: '解锁海岭锡砂 · 矿口升级为海岭铜锡矿 (T2)'
    },
    {
      id: 'bronze_smelting', era: 2, act: 1, prereqs: ['tin_prospecting'], cost: { copper: 310, tin: 160, masonry: 20, knowledge: 740 }, fireRelated: true,
      name: '双釜合铸青铜法', oceanName: '热泉双腔压铸青铜',
      effectTag: '解锁青铜锭与炉工 · 陶窑升级为青铜铸坊 (T2)', oceanEffectTag: '解锁深海青铜锭与炉师 · 升级为深海青铜铸室 (T2)'
    },
    {
      id: 'brick_firing', era: 2, act: 1, prereqs: ['dawn_of_bronze'], cost: { stone: 460, lumber: 340, masonry: 18, knowledge: 680 }, fireRelated: true,
      name: '巴比伦窑砖工艺', oceanName: '玄武热压凝结砖',
      effectTag: '粮仓/工坊原地升级 (T2) · 砌材升级为烧制砖石', oceanEffectTag: '鲜窖/工室原地升级 (T2) · 石坯升级为凝结玄武砖'
    },
    {
      id: 'brick_housing', era: 2, act: 1, prereqs: ['brick_firing'], cost: { stone: 500, lumber: 380, masonry: 24, knowledge: 820 },
      name: '恰塔尔休于夯砖民居', oceanName: '珊瑚石加固民居',
      effectTag: '窝棚原地升级为夯砖民居 (+3 人口/座, T2)', oceanEffectTag: '居穴原地升级为珊瑚民居 (+3 人口/座, T2)'
    },
    {
      id: 'bronze_plough', era: 2, act: 1, prereqs: ['bronze_smelting'], cost: { food: 520, lumber: 400, bronze: 18, knowledge: 880 },
      name: '美索不达米亚青铜深犁', oceanName: '铜刃潮坪耕耙',
      effectTag: '农田原地升级为灌溉庄园 (T2) · 工具升级为青铜农具', oceanEffectTag: '藻田原地升级为梯级藻贝田 (T2) · 礁具升级为青铜礁具'
    },
    {
      id: 'bronze_sawmill', era: 2, act: 1, prereqs: ['bronze_smelting'], cost: { lumber: 500, stone: 360, bronze: 16, knowledge: 860 },
      name: '埃及青铜木工锯', oceanName: '青铜巨藻割刃',
      effectTag: '伐木营原地升级为大型锯木厂 (T2)', oceanEffectTag: '采割棚原地升级为巨藻成材室 (T2)'
    },
    {
      id: 'clay_tablets', era: 2, act: 1, prereqs: ['dawn_of_bronze', 'brick_firing'], cost: { stone: 520, masonry: 24, knowledge: 840 },
      name: '苏美尔楔形文字', oceanName: '玄武声纹铭板',
      effectTag: '长老火塘原地升级为泥板书库 (+460 科限/座, T2)', oceanEffectTag: '议事礁原地升级为潮汐铭典馆 (+460 博限/座, T2)'
    },
    {
      id: 'coinage', era: 2, act: 1, prereqs: ['bronze_smelting', 'clay_tablets'], cost: { copper: 360, tin: 200, bronze: 22, knowledge: 1050 },
      name: '吕底亚琥珀金币', oceanName: '珠贝铭币通行制',
      effectTag: '解锁金币国库、司库财官、城邦金库与税率滑块', oceanEffectTag: '解锁珠贝国库、铭币财官、珠贝司库与税率滑块'
    },
    {
      id: 'agora_market', era: 2, act: 1, prereqs: ['coinage'], cost: { stone: 600, masonry: 26, gold: 220, knowledge: 1180 },
      name: '雅典阿哥拉集市法', oceanName: '暖流易货广场法',
      effectTag: '易物市集原地升级为城邦集市 (T2) · 开启 4:1 金币买卖', oceanEffectTag: '易货台原地升级为暖流广场 (T2) · 开启珠贝买卖'
    },

    // Act 2
    {
      id: 'loom_weaving', era: 2, act: 2, prereqs: ['brick_firing', 'bronze_plough'], cost: { lumber: 620, furs: 220, fabric: 18, gold: 290, knowledge: 1280 },
      name: '竖式织机与紫染精纺', oceanName: '深海多梭藻锦织机',
      effectTag: '织布坊原地升级为精纺染坊 (T2) · 织物升级为精纺织物', oceanEffectTag: '藻网室原地升级为发光藻锦坊 (T2) · 升级为发光藻锦'
    },
    {
      id: 'standard_weights', era: 2, act: 2, prereqs: ['coinage', 'agora_market'], cost: { stone: 680, bronze: 26, gold: 380, knowledge: 1380 },
      name: '尼普尔统一度量衡', oceanName: '深海标准度量衡',
      effectTag: '储物棚原地升级为砖石货栈 (T2) · 市场采购 -6%', oceanEffectTag: '储洞原地升级为玄武货栈 (T2) · 广场采购 -6%'
    },
    {
      id: 'masonry_engineering', era: 2, act: 2, prereqs: ['brick_firing', 'bronze_sawmill'], cost: { stone: 740, masonry: 30, bronze: 24, gold: 350, knowledge: 1450 },
      name: '迈锡尼巨石垒砌术', oceanName: '深海玄武互锁工程',
      effectTag: '采石坑升级为大型石矿场 (T2) · 全建筑造价 -4%', oceanEffectTag: '采礁坑升级为深海玄武采场 (T2) · 全营建造价 -4%'
    },
    {
      id: 'city_charter', era: 2, act: 2, prereqs: ['coinage', 'clay_tablets'], cost: { stone: 700, masonry: 32, fabric: 20, gold: 460, knowledge: 1550 },
      name: '《汉谟拉比法典》', oceanName: '深海礁邦成文法典',
      effectTag: '解锁青铜 4 政体（消除行政松弛）· 启迪青铜理念 ①', oceanEffectTag: '解锁礁邦 4 政体（消除行政松弛）· 启迪青铜理念 ①'
    },
    {
      id: 'river_wharf', era: 2, act: 2, prereqs: ['agora_market', 'bronze_sawmill'], cost: { lumber: 780, stone: 640, bronze: 30, fabric: 22, gold: 520, knowledge: 1650 },
      name: '腓尼基河港与桨船', oceanName: '深海洋流商栈与商舟',
      effectTag: '解锁河港商栈与严守恒被动商路（每座 +2 条）', oceanEffectTag: '解锁洋流商栈与严守恒被动商路（每座 +2 条）'
    },
    {
      id: 'bronze_levy', era: 2, act: 2, prereqs: ['bronze_smelting', 'city_charter'], cost: { stone: 740, bronze: 38, masonry: 32, gold: 580, knowledge: 1750 },
      name: '苏美尔青铜甲兵制', oceanName: '深海礁甲军制',
      effectTag: '哨塔升级为石墙兵营 (T2) · 解锁周边 3 城邦外交与征伐', oceanEffectTag: '礁塔升级为礁甲军营 (T2) · 解锁周边 3 邻礁经略'
    },
    {
      id: 'stone_aqueduct', era: 2, act: 2, prereqs: ['masonry_engineering', 'bronze_plough'], cost: { stone: 860, masonry: 36, bronze: 32, gold: 620, knowledge: 1850 },
      name: '坎儿井与高架石渠', oceanName: '承压玄武暖流干渠',
      effectTag: '灌溉水渠升级为石砌高架水渠 (T2)', oceanEffectTag: '导流渠升级为承压暖流干渠 (T2)'
    },
    {
      id: 'courtyard_villa_tech', era: 2, act: 2, prereqs: ['brick_housing', 'stone_aqueduct'], cost: { stone: 920, masonry: 40, fabric: 26, gold: 700, knowledge: 1950 },
      name: '克里特柱廊庭院', oceanName: '玄武拱顶暖流礁宅',
      effectTag: '长屋原地升级为柱廊庭院 (+7 人口/座, T2)', oceanEffectTag: '大穴原地升级为拱顶礁宅 (+7 人口/座, T2)'
    },
    {
      id: 'civic_theatre', era: 2, act: 2, prereqs: ['city_charter', 'loom_weaving'], cost: { stone: 880, masonry: 38, fabric: 28, gold: 740, knowledge: 2050 },
      name: '迪奥尼索斯露天剧场', oceanName: '深海声波和鸣礼堂',
      effectTag: '图腾广场升级为露天剧场 (T2) · 启迪青铜理念 ②', oceanEffectTag: '圣石台升级为声波礼堂 (T2) · 启迪青铜理念 ②'
    },
    {
      id: 'diplomatic_envoys', era: 2, act: 2, prereqs: ['river_wharf', 'bronze_levy'], cost: { fabric: 30, bronze: 38, gold: 820, knowledge: 2150 },
      name: '阿马尔奈外交信使', oceanName: '深海暗流外交信使',
      effectTag: '被动商路 +1 条 · 邻邦纳贡产出 +15%', oceanEffectTag: '洋流商路 +1 条 · 邻礁纳贡产出 +15%'
    },

    // Act 3
    {
      id: 'sun_cult', era: 2, act: 3, prereqs: ['civic_theatre', 'masonry_engineering'], cost: { stone: 1050, masonry: 46, bronze: 44, gold: 960, knowledge: 2280 },
      name: '卡尔纳克太阳神庙', oceanName: '深海潮汐圣殿',
      effectTag: '解锁祭司神庙（每座全局 +2% · 士气 +3%）', oceanEffectTag: '解锁潮汐圣殿（每座全局 +2% · 士气 +3%）'
    },
    {
      id: 'double_bellows', era: 2, act: 3, prereqs: ['bronze_smelting', 'standard_weights'], cost: { lumber: 940, copper: 600, tin: 360, bronze: 50, gold: 940, knowledge: 2380 }, fireRelated: true,
      name: '双皮囊持续鼓风', oceanName: '热泉双腔增压导流',
      effectTag: '炉工冶铸速度 +16% · 青铜转化 +6%', oceanEffectTag: '炉师压铸速度 +16% · 深海青铜转化 +6%'
    },
    {
      id: 'merchant_fleet', era: 2, act: 3, prereqs: ['river_wharf', 'diplomatic_envoys'], cost: { lumber: 1080, fabric: 40, bronze: 48, gold: 1120, knowledge: 2480 },
      name: '腓尼基远航商路法', oceanName: '深海远洋商舟法',
      effectTag: '被动商路 +1 条 · 商路运量 +20%', oceanEffectTag: '洋流商路 +1 条 · 商路运量 +20%'
    },
    {
      id: 'phalanx_tactics', era: 2, act: 3, prereqs: ['bronze_levy', 'double_bellows'], cost: { bronze: 60, fabric: 36, gold: 1180, knowledge: 2560 },
      name: '霍普利特青铜方阵', oceanName: '深海重甲合阵战术',
      effectTag: '全军战力 +22%', oceanEffectTag: '礁甲战力 +22%'
    },
    {
      id: 'codified_calendar', era: 2, act: 3, prereqs: ['clay_tablets', 'sun_cult'], cost: { stone: 1160, masonry: 52, gold: 1240, knowledge: 2660 },
      name: '巴比伦阴阳合历', oceanName: '深海大潮星历典',
      effectTag: '知识产出 +12% · 冬季减产缓解 20%', oceanEffectTag: '潮汐铭典 +12% · 寒流减产缓解 20%'
    },
    {
      id: 'metallurgy_casting', era: 2, act: 3, prereqs: ['double_bellows', 'codified_calendar'], cost: { copper: 760, tin: 480, bronze: 70, gold: 1420, knowledge: 2780 }, fireRelated: true,
      name: '商周失蜡精铸术', oceanName: '深海精模压铸术',
      effectTag: '全部成品转化 +5% · 青铜与工具额外 +8%', oceanEffectTag: '全部深海成品 +5% · 青铜与礁具额外 +8%'
    },
    {
      id: 'ziggurat_blueprint', era: 2, act: 3, prereqs: ['sun_cult', 'courtyard_villa_tech'], cost: { stone: 1380, masonry: 70, bronze: 78, gold: 1620, knowledge: 2900 }, optionalWonder: true,
      name: '乌尔阶梯圣塔蓝图', oceanName: '深海潮汐神殿蓝图',
      effectTag: '开启可选 4 阶奇观「青铜太阳阶梯塔」', oceanEffectTag: '开启可选 4 阶奇观「深海青铜潮汐神殿」'
    },
    {
      id: 'meteoric_iron_study', era: 2, act: 3, prereqs: ['double_bellows', 'phalanx_tactics'], cost: { stone: 1320, copper: 740, bronze: 82, gold: 1760, knowledge: 2880 },
      name: '陨铁锤锻初探', oceanName: '深海陨铁压锻初探',
      effectTag: '金属采矿 +6% · 全军战力 +8%', oceanEffectTag: '热泉采矿 +6% · 礁甲战力 +8%'
    },
    {
      id: 'high_heat_trial', era: 2, act: 3, prereqs: ['metallurgy_casting', 'meteoric_iron_study'], cost: { stone: 1460, lumber: 1120, copper: 800, bronze: 92, gold: 2050, knowledge: 3000 }, fireRelated: true,
      name: '木炭鼓风提温试炼', oceanName: '热泉裂谷增压提温',
      effectTag: '金属采矿 +12% · 冶铸速度 +8%', oceanEffectTag: '热泉采矿 +12% · 压铸速度 +8%'
    },
    {
      id: 'bloomery_sponge_iron', era: 2, act: 3, prereqs: ['high_heat_trial'], cost: { stone: 1650, masonry: 84, bronze: 112, gold: 2550, knowledge: 3150 }, fireRelated: true,
      name: '块炼炉制取海绵铁', oceanName: '热泉高压海绵铁法',
      effectTag: '冶铸速度 +10% · 青铜与工具转化 +5%', oceanEffectTag: '压铸速度 +10% · 青铜与礁具转化 +5%'
    },
    {
      id: 'folded_forging_slag', era: 2, act: 3, prereqs: ['bloomery_sponge_iron'], cost: { stone: 1850, masonry: 102, bronze: 132, fabric: 56, gold: 3050, knowledge: 3280 }, fireRelated: true,
      name: '反复折叠锻打排渣', oceanName: '折叠锻压排渣工艺',
      effectTag: '全军战力 +10% · 成品转化 +5%', oceanEffectTag: '礁甲战力 +10% · 深海成品转化 +5%'
    },
    {
      id: 'dawn_of_iron', era: 2, act: 3, prereqs: ['folded_forging_slag'],
      cost: { stone: 2100, masonry: 126, bronze: 160, fabric: 70, gold: 3650, knowledge: 3400 },
      extraReq: { buildings: { smelter: 3 } }, promotesToEra: 3,
      name: '赫梯渗碳淬火 · 铁器时代黎明', oceanName: '深海渗碳淬压 · 裂谷铁器黎明',
      effectTag: '文明原地晋升第 3 时代·铁器时代！', oceanEffectTag: '海国原地晋升第 3 时代·裂谷铁器时代！'
    },

    // =========================================================================
    // ERA 3 · 铁器时代（30 项：Act 1 10项 + Act 2 10项 + Act 3 10项）
    // 核心修复：imperial_academy 知识降至 3,600（6–7 座书库即可）；总精钢压至 ~7,800
    // =========================================================================
    // Act 1
    {
      id: 'bloomery_iron', era: 3, act: 1, prereqs: ['dawn_of_iron'], cost: { stone: 1650, bronze: 70, gold: 2100, knowledge: 3100 },
      name: '锻铁农具与铁砧', oceanName: '裂谷熟铁与深海铁砧',
      effectTag: '解锁铁矿与熟铁锭 · 工具升级为精铁工具 (T3)', oceanEffectTag: '解锁裂谷铁砂与淬海熟铁 · 升级为精钢礁具 (T3)'
    },
    {
      id: 'coal_prospecting', era: 3, act: 1, prereqs: ['dawn_of_iron'], cost: { stone: 1700, lumber: 1280, gold: 2200, knowledge: 3200 },
      name: '深层煤炭勘探', oceanName: '热泉硫碳裂隙勘探',
      effectTag: '解锁煤炭、煤矿工与煤矿竖井', oceanEffectTag: '解锁热泉硫碳、硫碳矿员与硫碳井'
    },
    {
      id: 'deep_iron_mining', era: 3, act: 1, prereqs: ['bloomery_iron', 'coal_prospecting'], cost: { lumber: 1800, stone: 1900, iron: 28, gold: 2550, knowledge: 3350 },
      name: '阿基米德螺旋排水矿道', oceanName: '深海螺旋排流矿道',
      effectTag: '金属矿井原地升级为深井金属矿 (T3)', oceanEffectTag: '海岭矿口原地升级为裂谷深井矿 (T3)'
    },
    {
      id: 'iron_plough', era: 3, act: 1, prereqs: ['bloomery_iron'], cost: { food: 1850, lumber: 1550, iron: 24, gold: 2450, knowledge: 3300 },
      name: '三圃轮作与重型铁犁', oceanName: '深海轮作与钢刃藻犁',
      effectTag: '灌溉庄园原地升级为铁犁大庄园 (T3)', oceanEffectTag: '梯级藻田原地升级为深海轮作藻场 (T3)'
    },
    {
      id: 'stone_townhouse_tech', era: 3, act: 1, prereqs: ['bloomery_iron'], cost: { stone: 1900, masonry: 52, iron: 26, gold: 2600, knowledge: 3400 },
      name: '罗马连栋石砌民宅', oceanName: '玄武拱耐压连栋礁居',
      effectTag: '夯砖民居原地升级为石砌民宅 (+4 人口/座, T3)', oceanEffectTag: '珊瑚民居原地升级为玄武礁居 (+4 人口/座, T3)'
    },
    {
      id: 'blast_furnace_tech', era: 3, act: 1, prereqs: ['deep_iron_mining', 'coal_prospecting'], cost: { stone: 2150, iron_ore: 680, coal: 420, iron: 36, gold: 3050, knowledge: 3500 }, fireRelated: true,
      name: '汉代水排双轴高炉', oceanName: '潮驱双轴热泉高炉',
      effectTag: '铸坊升级为双轴鼓风高炉 (T3) · 启迪铁器理念 ①', oceanEffectTag: '铸室升级为双轴热泉高炉 (T3) · 启迪铁器理念 ①'
    },
    {
      id: 'mint_reform', era: 3, act: 1, prereqs: ['bloomery_iron'], cost: { bronze: 70, iron: 30, gold: 2900, knowledge: 3450 },
      name: '银本位帝国铸币局', oceanName: '深海标准铭币署',
      effectTag: '金库升级为帝国铸币厂 (T3) · 税率上限 +5%', oceanEffectTag: '司库升级为深海铭币署 (T3) · 税率上限 +5%'
    },
    {
      id: 'pozzolan_cement', era: 3, act: 1, prereqs: ['coal_prospecting', 'stone_townhouse_tech'], cost: { stone: 2300, coal: 440, masonry: 62, gold: 3250, knowledge: 3500 },
      name: '罗马火山灰混凝土', oceanName: '深海火山灰水硬水泥',
      effectTag: '货栈升级为帝国大仓库 (T3) · 砌材升级为灰浆水泥', oceanEffectTag: '玄武货栈升级为钢骨仓 (T3) · 升级为火山灰水泥'
    },
    {
      id: 'iron_silos', era: 3, act: 1, prereqs: ['pozzolan_cement', 'iron_plough'], cost: { stone: 2250, iron: 38, masonry: 64, gold: 3350, knowledge: 3550 },
      name: '钢箍密封防潮粮仓', oceanName: '钢骨密封冷流鲜仓',
      effectTag: '砖砌粮仓升级为钢箍粮库 (T3 · 腐败再降)', oceanEffectTag: '保鲜仓升级为钢骨保鲜仓 (T3 · 损耗再降)'
    },
    {
      id: 'provincial_governor', era: 3, act: 1, prereqs: ['mint_reform', 'stone_townhouse_tech'], cost: { masonry: 66, iron: 36, gold: 3650, knowledge: 3550 },
      name: '波斯行省总督与御道', oceanName: '深海海省总督与主航道',
      effectTag: '解锁三路径行省整合与 2 项帝国政体', oceanEffectTag: '解锁三路径海省整合与 2 项海国政体'
    },

    // Act 2（平滑跨入帝国学院：knowledge 3,600，随后由 T3 学院 +1450/座 撑起 8,000–22,000 区间）
    {
      id: 'steel_carburizing', era: 3, act: 2, prereqs: ['blast_furnace_tech'], cost: { iron_ore: 980, coal: 620, iron: 54, gold: 4100, knowledge: 3580 }, fireRelated: true,
      name: '乌兹坩埚高碳钢', oceanName: '深海坩埚合金钢',
      effectTag: '开启双轴高炉「精钢冶炼槽」与应急手工渗碳', oceanEffectTag: '开启热泉高炉「合金钢槽」与应急压渗'
    },
    {
      id: 'glass_blowing', era: 3, act: 2, prereqs: ['coal_prospecting', 'pozzolan_cement'], cost: { stone: 2500, coal: 680, masonry: 72, gold: 4400, knowledge: 3580 }, fireRelated: true,
      name: '叙利亚吹制光学玻璃', oceanName: '深海热泉耐压晶镜',
      effectTag: '解锁玻璃工坊与光学玻璃制造', oceanEffectTag: '解锁热泉晶镜室与耐压晶镜熔铸'
    },
    {
      id: 'imperial_academy', era: 3, act: 2, prereqs: ['glass_blowing', 'provincial_governor'], cost: { stone: 2800, masonry: 88, glass: 26, gold: 5600, knowledge: 3600 },
      name: '亚历山大博学学院', oceanName: '深海博物总院',
      effectTag: '泥板书库原地升级为帝国学院 (+1450 科限/座, T3) · 开辟学院区 · 启迪铁器理念 ②',
      oceanEffectTag: '铭典馆原地升级为博物总院 (+1450 博限/座, T3) · 开辟博物院区 · 启迪铁器理念 ②'
    },
    {
      id: 'mechanical_power', era: 3, act: 2, prereqs: ['steel_carburizing', 'iron_plough'], cost: { lumber: 2450, stone: 2350, iron: 62, steel: 150, gold: 4800, knowledge: 4600 },
      name: '水轮凸轮机械传动', oceanName: '潮汐涡轮机械传动',
      effectTag: '解锁水车磨坊与自定义优先级机械动力网格', oceanEffectTag: '解锁潮汐轮机站与自定义优先级潮汐动力网格'
    },
    {
      id: 'iron_rebar', era: 3, act: 2, prereqs: ['steel_carburizing', 'pozzolan_cement'], cost: { stone: 2800, masonry: 88, steel: 210, gold: 5400, knowledge: 5400 },
      name: '《建筑十书》拱券大厦', oceanName: '钢骨承压多层礁厦',
      effectTag: '柱廊庭院升级为帝国公寓楼 (+10 人口/座, T3) · 砌材建造 -10%', oceanEffectTag: '拱顶礁宅升级为多层钢骨礁厦 (+10 人口/座, T3) · 砌材建造 -10%'
    },
    {
      id: 'iron_infantry', era: 3, act: 2, prereqs: ['steel_carburizing', 'provincial_governor'], cost: { iron: 78, steel: 240, gold: 5900, knowledge: 5800 },
      name: '罗马百人队常备军团', oceanName: '深海钢甲卫团制',
      effectTag: '石墙兵营原地升级为铁甲要塞 (+4 军团/座, T3)', oceanEffectTag: '礁甲军营原地升级为深海钢堡 (+4 卫团/座, T3)'
    },
    {
      id: 'grand_harbor_tech', era: 3, act: 2, prereqs: ['pozzolan_cement', 'mint_reform'], cost: { lumber: 2700, masonry: 84, iron: 66, fabric: 52, gold: 5600, knowledge: 5600 },
      name: '亚历山大深水大港', oceanName: '深海洋流总港工程',
      effectTag: '河港商栈升级为帝国大港 (+3 商路/座, T3) · 织物升级为工业帆布', oceanEffectTag: '洋流商栈升级为洋流总港 (+3 商路/座, T3) · 升级为钢丝藻网'
    },
    {
      id: 'imperial_exchange', era: 3, act: 2, prereqs: ['grand_harbor_tech', 'provincial_governor', 'steel_carburizing'], cost: { stone: 2800, masonry: 92, steel: 230, gold: 6400, knowledge: 6400 },
      name: '威尼斯复式记账交易所', oceanName: '深海复式总商所',
      effectTag: '城邦集市升级为帝国交易所 (T3) · 商路卖出加成 +12%', oceanEffectTag: '暖流广场升级为深海总商所 (T3) · 洋流卖出加成 +12%'
    },
    {
      id: 'movable_type', era: 3, act: 2, prereqs: ['imperial_academy', 'steel_carburizing'], cost: { lumber: 3100, iron: 96, steel: 320, fabric: 72, gold: 7800, knowledge: 8200 },
      name: '毕昇-古腾堡活字印刷术', oceanName: '深海声纹批量铭印术',
      effectTag: '解锁活字印书坊（每座与帝国学院交叉协同 +3.5% 科学）', oceanEffectTag: '解锁声纹铭印厅（每座与博物总院交叉协同 +3.5% 博物）'
    },
    {
      id: 'optical_astronomy', era: 3, act: 2, prereqs: ['imperial_academy', 'glass_blowing', 'steel_carburizing'], cost: { steel: 360, glass: 56, masonry: 105, gold: 8400, knowledge: 9200 },
      name: '托勒密星盘与光学天文', oceanName: '深海晶镜声呐星历学',
      effectTag: '解锁观星天文台（通电 +1650 科限/座）与行星轨道视野', oceanEffectTag: '解锁晶镜观潮台（通电 +1650 博限/座）与全球海盆轨道视野'
    },

    // Act 3（精钢需求平滑递进，告别 43,700 发呆墙）
    {
      id: 'precision_machinery', era: 3, act: 3, prereqs: ['mechanical_power', 'steel_carburizing', 'glass_blowing'], cost: { iron: 118, steel: 460, glass: 64, gold: 9600, knowledge: 11200 },
      name: '安提基特拉精密齿轮', oceanName: '深海精密耐压齿轮',
      effectTag: '工坊升级为精密机械工坊 (T3) · 水车每槽发电升至 +4 MW', oceanEffectTag: '工室升级为深海精密工室 (T3) · 轮机每槽升至 +4 MW'
    },
    {
      id: 'civic_republic', era: 3, act: 3, prereqs: ['imperial_academy', 'movable_type'], cost: { masonry: 122, fabric: 78, gold: 10200, knowledge: 12000 },
      name: '《十二铜表法》与元老院宪政', oceanName: '深海铭典与议会宪政',
      effectTag: '解锁帝国政体「共和议会」（科学 +15% · 士气 +5%）', oceanEffectTag: '解锁海国政体「深海共和议会」（博物 +15% · 士气 +5%）'
    },
    {
      id: 'coke_smelting', era: 3, act: 3, prereqs: ['steel_carburizing', 'precision_machinery'], cost: { iron_ore: 2100, coal: 1380, steel: 580, gold: 11200, knowledge: 13200 }, fireRelated: true,
      name: '达比焦炭炼铁与搅炼脱碳法', oceanName: '高纯硫碳裂谷精炼法',
      effectTag: '高炉精钢炉效 +18% · 煤炭燃料消耗 -15%', oceanEffectTag: '热泉高炉合金钢 +18% · 硫碳消耗 -15%'
    },
    {
      id: 'steel_logistics', era: 3, act: 3, prereqs: ['iron_infantry', 'grand_harbor_tech'], cost: { food: 2900, steel: 540, fabric: 84, gold: 11500, knowledge: 13600 },
      name: '帝国驰道与铁甲后勤', oceanName: '深海高速洋流补给网',
      effectTag: '全军战力 +20% · 占领行省驻军需求 -1', oceanEffectTag: '钢甲战力 +20% · 占领海省驻军需求 -1'
    },
    {
      id: 'continental_federation', era: 3, act: 3, prereqs: ['civic_republic', 'iron_infantry'], cost: { masonry: 135, steel: 660, glass: 82, gold: 12400, knowledge: 14800 },
      name: '德洛斯-大陆联邦同盟', oceanName: '深海诸省联邦盟约',
      effectTag: '解锁政体「大陆联邦」（免行省维护 · 大一统红利 +22%）', oceanEffectTag: '解锁政体「深海诸省联邦」（免海省维护 · 大一统 +22%）'
    },
    {
      id: 'scientific_method', era: 3, act: 3, prereqs: ['optical_astronomy', 'movable_type'], cost: { steel: 620, glass: 102, gold: 13600, knowledge: 16200 },
      name: '培根实证科学方法', oceanName: '深海实证博物学方法',
      effectTag: '科学产出 +14% · 印书坊与学院协同增幅 ×1.20', oceanEffectTag: '博物产出 +14% · 铭印厅与总院协同增幅 ×1.20'
    },
    {
      id: 'iron_wonder_blueprint', era: 3, act: 3, prereqs: ['scientific_method', 'iron_rebar'], cost: { masonry: 175, steel: 680, glass: 116, gold: 14800, knowledge: 17200 }, optionalWonder: true,
      name: '亚历山大灯塔总蓝图', oceanName: '裂谷观测穹顶总蓝图',
      effectTag: '开启可选 4 阶奇观「星仪大图书馆与钢铁灯塔」', oceanEffectTag: '开启可选 4 阶奇观「裂谷钢骨观测穹顶」'
    },
    {
      id: 'high_pressure_vessel', era: 3, act: 3, prereqs: ['coke_smelting', 'precision_machinery'], cost: { iron: 160, steel: 780, coal: 1750, gold: 16000, knowledge: 18400 }, fireRelated: true,
      name: '威尔金森精密镗床与高压钢缸', oceanName: '深海耐压精密合金缸',
      effectTag: '熟铁与精钢转化 +8% · 高炉精钢炉效再 +8%', oceanEffectTag: '熟铁与合金钢转化 +8% · 热泉高炉炉效再 +8%'
    },
    {
      id: 'experimental_steam', era: 3, act: 3, prereqs: ['high_pressure_vessel', 'scientific_method'], cost: { steel: 900, glass: 132, coal: 2050, gold: 18200, knowledge: 20000 }, fireRelated: true,
      name: '纽科门大气蒸汽泵试验', oceanName: '深海热泉超压涡轮试验',
      effectTag: '解锁实验蒸汽锅炉 (+6 MW · 严守 0.65 煤/s)', oceanEffectTag: '解锁热泉超压涡轮 (+6 MW · 严守 0.65 碳/s)'
    },
    {
      id: 'dawn_of_steam', era: 3, act: 3, prereqs: ['experimental_steam', 'precision_machinery'],
      cost: { masonry: 240, steel: 1180, glass: 168, coal: 2450, gold: 22500, knowledge: 22000 },
      extraReq: { buildings: { steam_boiler: 1 } }, unlocksPrestigeTier: 'T1_CRITICAL',
      name: '瓦特分离冷凝蒸汽机 · 临界星火', oceanName: '双级热泉循环动力机 · 临界星火',
      effectTag: '迈入工业新纪元 · 解锁「T1 临界星火重置协议」与 CRISPR 基因改造！',
      oceanEffectTag: '迈入深海动力纪元 · 解锁「T1 临界星火重置协议」与 CRISPR 基因改造！'
    }
  ];

  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));

  return {
    TECHS,
    TECH_BY_ID
  };
});
