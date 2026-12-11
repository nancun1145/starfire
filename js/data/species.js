// 星火 Sim Core V3 · 物种 / 类群 / 地形 / 星球地质词缀 / 早期印记单一数据源与自动文案生成器
// 零 DOM / 零 WebGL / 零外部依赖；所有数值效果只在此定义一次，文案实时编译零漂移，水栖 5 族 100% 零禁用词。
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./evolution'));
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.species = factory(root.STARFIRE_V3.evolution);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (EVO) {
  'use strict';

  const KINGDOM_NAMES = {
    animal: '动物',
    plant: '植物',
    fungi: '真菌'
  };

  // 六大结构性生态分歧分组（真·规则改写级）
  const AQUATIC_SET = new Set(['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']);
  const FUNGI_SET = new Set(['lichenoid', 'mycelial', 'agaric']);
  const CARNIVORE_SET = new Set(['lupine', 'felid', 'mantis']);
  const PLANT_SET = new Set(['laminarian', 'arborean', 'cactoid', 'dionaean']);
  const AVIAN_SET = new Set(['corvid', 'pterosaur']);
  const SWARM_SET = new Set(['antid', 'arachnid']);

  const CLADE_RULES = {
    fungi_compost: {
      id: 'fungi_compost',
      name: '菌丝腐殖闭环',
      oceanName: '深海腐殖闭环',
      summary: '不依赖标准农田：林木工(+0.62/人)与采石工(+0.45/人)直接产出腐殖养分，产业网灰肥闭环额外转化富余木材为粮，且余粮几乎不腐败。',
      oceanSummary: '不依赖标准藻田：采藻工(+0.62/人)与采礁工(+0.45/人)直接产出腐殖养分，闭环额外转化富余藻材为食源，且储粮几乎不腐败。',
      lumberFoodPerWorker: 0.62,
      quarryFoodPerWorker: 0.45,
      farmMult: 0.85,
      spoilageMult: 0.30,
      compostMode: true
    },
    carnivore_hunt: {
      id: 'carnivore_hunt',
      name: '围猎蓄牧与战团供粮',
      oceanName: '海沟围猎与卫阵供粮',
      summary: '改写农耕结构：农田效率 -35%，但围猎营与畜牧栏 +60%，且每名闲置卫士自动巡猎供粮(+0.80/人)与毛皮(+0.22/人)，卫士士气压力减半。',
      oceanSummary: '改写藻田结构：藻田效率 -35%，但深海捕捞与养殖栏 +60%，且每名闲置礁卫自动巡猎供藻贝(+0.80/人)与韧皮(+0.22/人)，卫士士气压力减半。',
      farmMult: 0.65,
      huntBuildingMult: 1.60,
      guardFoodPerFreeSoldier: 0.80,
      guardFursPerFreeSoldier: 0.22,
      soldierMoralePenaltyMult: 0.50
    },
    plant_photosyn: {
      id: 'plant_photosyn',
      name: '光合节律与树脂矿化',
      oceanName: '表光节律与礁根矿化',
      summary: '口粮消耗 -25%，晴暖季产出 +12%、阴寒季 -14%；根系随人口持续分泌硬化树脂补充石料与黏土，人口生长 -12% 但单人效率 +9%。',
      oceanSummary: '藻贝消耗 -25%，清流暖季产出 +12%、浊寒季 -14%；根系随人口持续析出玄武矿质补充礁石与硅泥，人口生长 -12% 但单人效率 +9%。',
      foodConsumeMult: 0.75,
      sunnySeasonProdMult: 1.12,
      dimSeasonProdMult: 0.86,
      sappyStonePerPop: 0.05,
      sappyStoneBase: 0.22,
      popGrowthMult: 0.88,
      workerEffMult: 1.09
    },
    insectoid_swarm: {
      id: 'insectoid_swarm',
      name: '集群高密度巢穴',
      oceanName: '集群高密度礁巢',
      summary: '改写人口结构：住房人口上限 +55%、人口增速 +35%、个体口粮消耗 -28%，但单人基础效率 -18%；全建筑涨价蠕变 -0.02 且拥挤士气压力减半。',
      oceanSummary: '改写人口结构：礁居人口上限 +55%、人口增速 +35%、个体藻贝消耗 -28%，但单人基础效率 -18%；全建筑涨价蠕变 -0.02 且拥挤士气压力减半。',
      housingCapMult: 1.55,
      popGrowthMult: 1.35,
      foodConsumeMult: 0.72,
      workerEffMult: 0.82,
      costScaleDelta: -0.02,
      overcrowdMoralePenaltyMult: 0.50
    },
    avian_sky: {
      id: 'avian_sky',
      name: '高空走廊与勘探专精',
      oceanName: '高流走廊与勘探专精',
      summary: '天然 +1 免费商帮走廊运力，地貌勘探提速 +30%，袭扰预警翻倍且战损 -15%；轻骨体格令深井金属采矿 -10%。',
      oceanSummary: '天然 +1 免费洋流商运力，海沟勘探提速 +30%，袭扰预警翻倍且战损 -15%；深井热泉采矿 -10%。',
      freeTradeRoutes: 1,
      scoutSpeedMult: 1.30,
      raidWarnMult: 2.0,
      raidLossMult: 0.85,
      oreMult: 0.90
    },
    standard: {
      id: 'standard',
      name: '均衡定居体系',
      oceanName: '均衡浅礁体系',
      summary: '完整适配标准农耕、矿冶闭环与均衡城邦制度，无结构性短板。',
      oceanSummary: '完整适配标准潮汐藻田、热泉闭环与均衡深海城邦制度，无结构性短板。'
    }
  };

  // 水栖栖息地通用底层规则（5 族共享，100% 零明火/零干陆禁用词）
  const AQUATIC_HABITAT_RULE = {
    name: '深海热泉与洋流法则',
    summary: '全文明依托深海热泉压差、沉降化学与洋流涡轮运转（高温热泉设施造价 +5%），免疫贫流与浊流减益，洋流商帮运量 +10%。',
    fireSmeltCostMult: 1.05,
    tradeVolumeMult: 1.10,
    rainMoraleImmune: true,
    droughtImmune: true
  };

  // 1. 9 大类群
  const GENERA = [
    {
      id: 'humanoid', kingdom: 'animal', name: '类人', shortName: '类人', latin: '灵长支系',
      sharedTraitName: '双手灵巧',
      mods: { craftMult: 1.06, buildCostMult: 0.95, terrainPenaltyImmune: true }
    },
    {
      id: 'carnivora', kingdom: 'animal', name: '兽类', shortName: '兽类', latin: '食肉哺乳系',
      sharedTraitName: '嗅觉灵敏',
      mods: { huntMult: 1.14, armyPowerMult: 1.12, raidLootMult: 1.15, snowImmune: true }
    },
    {
      id: 'reptilian', kingdom: 'animal', name: '爬行类', shortName: '爬行', latin: '鳞甲变温系',
      sharedTraitName: '厚鳞变温',
      mods: { foodConsumeMult: 0.86, raidLossMult: 0.86, summerProdBonus: 0.06 }
    },
    {
      id: 'avian', kingdom: 'animal', name: '鸟类', shortName: '鸟类', latin: '中空羽翼系',
      sharedTraitName: '轻骨远视',
      mods: { stoneBuildCostMult: 0.90, raidWarnMult: 2.0 }
    },
    {
      id: 'insectoid', kingdom: 'animal', name: '节肢', shortName: '节肢', latin: '外骨骼系',
      sharedTraitName: '信息素分工',
      mods: { costScaleDelta: -0.01, overcrowdMoralePenaltyMult: 0.65 }
    },
    {
      id: 'aquatic_symbiotic', kingdom: 'animal', name: '水栖', shortName: '水栖', latin: '海洋智慧系',
      sharedTraitName: '亲水协流',
      mods: { foodMult: 1.10, craftMult: 1.05, rainMoraleImmune: true }
    },
    {
      id: 'amphibian', kingdom: 'animal', name: '两栖', shortName: '两栖', latin: '湿皮两栖系',
      sharedTraitName: '水陆通达',
      mods: { foodMult: 1.08, tradeVolumeMult: 1.10, gatherClickMult: 1.12 }
    },
    {
      id: 'plant', kingdom: 'plant', name: '植物', shortName: '植物', latin: '光合扎根系',
      sharedTraitName: '光合扎根',
      mods: { capMult: 1.06 }
    },
    {
      id: 'fungi', kingdom: 'fungi', name: '真菌', shortName: '真菌', latin: '分解菌网系',
      sharedTraitName: '菌丝分解',
      mods: { capMult: 1.06 }
    }
  ];

  // 2. 23 个物种（单一数据源）
  const SPECIES_CATALOG = [
    {
      id: 'homo_sapiens', genusId: 'humanoid', name: '人类', clade: '全能均衡', move: 'walk',
      tagline: '适应迅捷、善于发明创造，没有明显短板',
      traits: [
        { name: '善于创造', tone: 'pos', mods: { techCostMult: 0.92 } },
        { name: '适应力强', tone: 'pos', mods: { allProdMult: 1.03, moraleBonus: 3 } },
        { name: '各执己见', tone: 'neg', mods: { armyPowerMult: 0.92 } }
      ]
    },
    {
      id: 'homo_borealis', genusId: 'humanoid', name: '冰原人', clade: '耐寒力士', move: 'walk',
      tagline: '体格壮实不怕寒冬，擅长采石采矿与金属打磨',
      traits: [
        { name: '耐寒体格', tone: 'pos', mods: { winterPenaltyMult: 0.50, stoneMult: 1.14, oreMult: 1.10 } },
        { name: '打磨老手', tone: 'pos', mods: { metalCraftMult: 1.08 } },
        { name: '饭量偏大', tone: 'neg', mods: { foodConsumeMult: 1.12 } }
      ]
    },
    {
      id: 'lupine', genusId: 'carnivora', name: '狼族', clade: '群猎战团', move: 'walk',
      tagline: '成群围猎与远途奔袭，适合以战养战与快节奏商帮',
      traits: [
        { name: '狼群围猎', tone: 'pos', mods: { armyPowerMult: 1.18, raidLootMult: 1.18 } },
        { name: '长途奔袭', tone: 'pos', mods: { scoutSpeedMult: 1.20, tradeVolumeMult: 1.14 } },
        { name: '粗放思辨', tone: 'neg', mods: { techCostMult: 1.04 } }
      ]
    },
    {
      id: 'felid', genusId: 'carnivora', name: '猫族', clade: '寒夜巧匠', move: 'walk',
      tagline: '风雪寒夜尤为敏锐，手巧好学但厌恶重体力苦役',
      traits: [
        { name: '寒夜敏锐', tone: 'pos', mods: { winterStormProdMult: 1.16 } },
        { name: '手巧好奇', tone: 'pos', mods: { craftMult: 1.08, knowledgeMult: 1.10 } },
        { name: '不喜苦力', tone: 'neg', mods: { lumberMult: 0.90, stoneMult: 0.90 } }
      ]
    },
    {
      id: 'gecko', genusId: 'reptilian', name: '壁虎族', clade: '攀岩伪装', move: 'walk',
      tagline: '攀崖采矿与拟态保命出众，但天冷易迟缓',
      traits: [
        { name: '变色伪装', tone: 'pos', mods: { raidLossMult: 0.65 } },
        { name: '飞檐走壁', tone: 'pos', mods: { stoneMult: 1.12, oreMult: 1.12, craftMult: 1.05 } },
        { name: '冷血怕冻', tone: 'neg', mods: { winterPenaltyMult: 1.35 } }
      ]
    },
    {
      id: 'tortoisan', genusId: 'reptilian', name: '陆龟族', clade: '重甲长寿', move: 'walk',
      tagline: '厚甲减伤、长寿积淀知识与仓储，但节奏偏慢',
      traits: [
        { name: '厚重龟壳', tone: 'pos', mods: { raidLossMult: 0.58, capMult: 1.15 } },
        { name: '长寿积累', tone: 'pos', mods: { knowledgeMult: 1.12 } },
        { name: '慢性子', tone: 'neg', mods: { popGrowthMult: 0.88, queueSpeedMult: 0.86 } }
      ]
    },
    {
      id: 'corvid', genusId: 'avian', name: '鸦族', clade: '巧嘴智禽', move: 'fly',
      tagline: '极善储藏与巧造器具，精打细算但近战脆弱',
      traits: [
        { name: '储藏能手', tone: 'pos', mods: { knowledgeCapMult: 1.14, spoilageMult: 0.55, goldMult: 1.08 } },
        { name: '巧嘴造物', tone: 'pos', mods: { craftMult: 1.07 } },
        { name: '骨质轻脆', tone: 'neg', mods: { raidLossMult: 1.18 } }
      ]
    },
    {
      id: 'pterosaur', genusId: 'avian', name: '翼龙族', clade: '跨海滑翔', move: 'fly',
      tagline: '顺风滑翔称雄远途商贸，但厌恶狭窄井下采煤',
      traits: [
        { name: '乘风滑翔', tone: 'pos', mods: { tradeVolumeMult: 1.22, tradeDiscountMult: 0.90 } },
        { name: '高氧肺活量', tone: 'pos', mods: { allProdMult: 1.03, moraleBonus: 4 } },
        { name: '畏惧井巷', tone: 'neg', mods: { coalMult: 0.88 } }
      ]
    },
    {
      id: 'antid', genusId: 'insectoid', name: '蚁族', clade: '地底蚁巢', move: 'walk',
      tagline: '繁衍迅猛、掘进建城如潮，但科研偏保守',
      traits: [
        { name: '极速繁殖', tone: 'pos', mods: { popGrowthMult: 1.20 } },
        { name: '擅长掘进', tone: 'pos', mods: { stoneMult: 1.14, oreMult: 1.14, buildCostMult: 0.95 } },
        { name: '按部就班', tone: 'neg', mods: { techCostMult: 1.08 } }
      ]
    },
    {
      id: 'mantis', genusId: 'insectoid', name: '螳螂族', clade: '镰刀猎手', move: 'walk',
      tagline: '锋刃前肢精于冶锻与搏杀，但独居占房多',
      traits: [
        { name: '快刀前肢', tone: 'pos', mods: { metalCraftMult: 1.12, armyPowerMult: 1.20 } },
        { name: '以战养战', tone: 'pos', mods: { raidLootMult: 1.25 } },
        { name: '独来独往', tone: 'neg', mods: { housingCapMult: 0.90 } }
      ]
    },
    {
      id: 'octigoran', genusId: 'aquatic_symbiotic', name: '章鱼族', clade: '八腕多开', move: 'swim', queueBonus: 2,
      tagline: '八条腕足并发建造与精炼，皮肤变色瞬时传讯',
      traits: [
        { name: '八腕多开', tone: 'pos', mods: { queueCapBonus: 2, craftMult: 1.09 } },
        { name: '变色交流', tone: 'pos', mods: { knowledgeMult: 1.10 } },
        { name: '高压精炼严苛', tone: 'neg', mods: { fireSmeltCostMult: 1.06 } }
      ]
    },
    {
      id: 'chlorosalamander', genusId: 'amphibian', name: '绿螈族', clade: '共生绿藻', move: 'swim',
      tagline: '晴日共生绿藻省口粮、断肢再生抗伤，唯独怕阴冷',
      traits: [
        { name: '共生省粮', tone: 'pos', mods: { sunnyFoodConsumeMult: 0.78 } },
        { name: '断肢再生', tone: 'pos', mods: { raidLossMult: 0.62 } },
        { name: '怕阴雨霜雪', tone: 'neg', mods: { cloudyRainProdMult: 0.88 } }
      ]
    },
    {
      id: 'teuthid', genusId: 'aquatic_symbiotic', name: '乌贼族', clade: '发光群游', move: 'swim',
      tagline: '寒浊深流中发光成阵，科研与集群战力俱佳',
      traits: [
        { name: '深流发光', tone: 'pos', mods: { winterStormProdMult: 1.14, knowledgeMult: 1.12 } },
        { name: '成群结阵', tone: 'pos', mods: { armyPowerMult: 1.18 } },
        { name: '柔体缺甲', tone: 'neg', mods: { raidLossMult: 1.18 } }
      ]
    },
    {
      id: 'carcinid', genusId: 'aquatic_symbiotic', name: '蟹族', clade: '重甲筑巢', move: 'swim',
      tagline: '厚壳重螯稳守礁城、建巢省料，但远运略缓',
      traits: [
        { name: '重甲护身', tone: 'pos', mods: { raidLossMult: 0.66, armyPowerMult: 1.16 } },
        { name: '潮汐筑巢', tone: 'pos', mods: { buildCostMult: 0.94 } },
        { name: '横行缓运', tone: 'neg', mods: { tradeVolumeMult: 0.90 } }
      ]
    },
    {
      id: 'arachnid', genusId: 'insectoid', name: '蛛族', clade: '织网伏击', move: 'walk',
      tagline: '吐丝精纺与光学细作独步天下，但严冬略显迟钝',
      traits: [
        { name: '丝线巧手', tone: 'pos', mods: { glassCraftMult: 1.14, craftMult: 1.08 } },
        { name: '织网伏击', tone: 'pos', mods: { armyPowerMult: 1.14 } },
        { name: '畏寒休眠', tone: 'neg', mods: { winterPenaltyMult: 1.32 } }
      ]
    },
    {
      id: 'cetacean', genusId: 'aquatic_symbiotic', name: '鲸豚族', clade: '远海歌者', move: 'swim',
      tagline: '洋流歌声万里传学、远洋商贸称王，但巨躯采掘略缓',
      traits: [
        { name: '远距歌声', tone: 'pos', mods: { knowledgeMult: 1.12 } },
        { name: '沧海商盟', tone: 'pos', mods: { tradeVolumeMult: 1.22, goldMult: 1.12 } },
        { name: '深海巨躯', tone: 'neg', mods: { lumberMult: 0.88, stoneMult: 0.88 } }
      ]
    },
    {
      id: 'laminarian', genusId: 'plant', name: '巨藻族', clade: '海底森林', move: 'sessile_water', sessile: true,
      tagline: '连片潮汐藻林感知洋流，繁衍稳健但远运稍缓',
      traits: [
        { name: '潮汐感知', tone: 'pos', mods: { raidLossMult: 0.72, weatherPenaltyMult: 0.72 } },
        { name: '藻林连片', tone: 'pos', mods: { popGrowthMult: 1.20 } },
        { name: '扎根礁床', tone: 'neg', mods: { tradeVolumeMult: 0.88 } }
      ]
    },
    {
      id: 'arborean', genusId: 'plant', name: '巨木族', clade: '千年古木', move: 'sessile', sessile: true,
      tagline: '地下根系共享仓储、长老积淀深厚，但生长沉缓',
      traits: [
        { name: '根系连网', tone: 'pos', mods: { capMult: 1.14, stoneMult: 1.08 } },
        { name: '千年记忆', tone: 'pos', mods: { knowledgeMult: 1.14 } },
        { name: '枝干缓生', tone: 'neg', mods: { popGrowthMult: 0.90 } }
      ]
    },
    {
      id: 'cactoid', genusId: 'plant', name: '仙人掌族', clade: '荒漠储水', move: 'sessile', sessile: true,
      tagline: '旱季储水、浑身尖刺护体，但连绵雨季效率低',
      traits: [
        { name: '茎干储水', tone: 'pos', mods: { droughtFoodConsumeMult: 0.65 } },
        { name: '尖刺重甲', tone: 'pos', mods: { raidLossMult: 0.70 } },
        { name: '怕涝积水', tone: 'neg', mods: { rainProdMult: 0.86 } }
      ]
    },
    {
      id: 'dionaean', genusId: 'plant', name: '捕蝇草族', clade: '电闪捕手', move: 'sessile', sessile: true,
      tagline: '生物电脉冲迅捷守备并捕食补粮，但扎根难远商',
      traits: [
        { name: '生物电脉冲', tone: 'pos', mods: { armyPowerMult: 1.20 } },
        { name: '捕食补给', tone: 'pos', mods: { foodMult: 1.14 } },
        { name: '扎根难迁', tone: 'neg', mods: { tradeVolumeMult: 0.88 } }
      ]
    },
    {
      id: 'lichenoid', genusId: 'fungi', name: '地衣族', clade: '石上先锋', move: 'sessile', sessile: true,
      tagline: '抗极寒抗干旱、溶石成矿，唯繁衍缓慢',
      traits: [
        { name: '极端耐受', tone: 'pos', mods: { winterImmune: true, droughtImmune: true } },
        { name: '溶岩成矿', tone: 'pos', mods: { stoneMult: 1.15, oreMult: 1.12 } },
        { name: '极缓扩张', tone: 'neg', mods: { popGrowthMult: 0.88 } }
      ]
    },
    {
      id: 'mycelial', genusId: 'fungi', name: '菌网族', clade: '地下大网', move: 'sessile', sessile: true,
      tagline: '地下巨网同步思考协作，避强日照而兴于阴凉',
      traits: [
        { name: '全网协同', tone: 'pos', mods: { knowledgeMult: 1.12, allProdMult: 1.03 } },
        { name: '深层分解', tone: 'pos', mods: { spoilageMult: 0.70 } },
        { name: '畏惧烈日', tone: 'neg', mods: { sunnyDayProdMult: 0.88 } }
      ]
    },
    {
      id: 'agaric', genusId: 'fungi', name: '伞菌族', clade: '孢子云', move: 'sessile', sessile: true,
      tagline: '孢子随风爆发繁衍与商贸，但个体寿命短难积学问',
      traits: [
        { name: '孢子弥散', tone: 'pos', mods: { popGrowthMult: 1.22, tradeVolumeMult: 1.12 } },
        { name: '迅速腐解', tone: 'pos', mods: { foodMult: 1.12 } },
        { name: '子实短寿', tone: 'neg', mods: { knowledgeMult: 0.90 } }
      ]
    }
  ];

  // 3. 6 大栖息地形 + 4 史前印记
  const HABITAT_OPTIONS = [
    {
      id: 'valley', evolveBiome: 'grassland', name: '河谷平原', oceanName: '浅礁暖坪',
      mods: { farmMult: 1.12, buildCostMult: 0.96 }
    },
    {
      id: 'coastal', evolveBiome: 'oceanic', name: '海湾浅滩', oceanName: '暖流礁湾',
      mods: { tradeVolumeMult: 1.14, oreMult: 1.08, foodMult: 1.06 }
    },
    {
      id: 'highland', evolveBiome: 'volcanic', name: '火山矿区', oceanName: '裂谷热泉区',
      mods: { oreMult: 1.14, coalMult: 1.12, stoneMult: 1.10 },
      penaltyMods: { farmMult: 0.90 }
    },
    {
      id: 'savanna', evolveBiome: 'savanna', name: '稀树草原', oceanName: '开阔洋流区',
      mods: { armyPowerMult: 1.12, huntMult: 1.14, farmMult: 1.06 },
      penaltyMods: { lumberMult: 0.88 }
    },
    {
      id: 'taiga', evolveBiome: 'taiga', name: '寒带森林', oceanName: '寒流巨藻林',
      mods: { popGrowthMult: 1.16, lumberMult: 1.12 },
      penaltyMods: { winterExtraCold: true }
    },
    {
      id: 'desert', evolveBiome: 'desert', name: '干旱荒漠', oceanName: '深海玄武礁原',
      mods: { stoneMult: 1.16, goldMult: 1.08 },
      penaltyMods: { lumberMult: 0.86, droughtChanceBonus: 0.22 }
    }
  ];

  const EARLY_IMPRINTS = [
    {
      id: 'fluid_membrane', group: 'imprint1', groupTitle: '外膜印记', name: '柔韧脂质外膜',
      mods: { allProdMult: 1.03, gatherClickMult: 1.12 }
    },
    {
      id: 'silicate_wall', group: 'imprint1', groupTitle: '外膜印记', name: '硅质硬壳包被',
      mods: { capMult: 1.10, raidLossMult: 0.85 }
    },
    {
      id: 'chemosynthesis', group: 'imprint2', groupTitle: '代谢印记', name: '化能自养代谢',
      mods: { winterImmune: true, stoneMult: 1.06, oreMult: 1.08, coalMult: 1.08 }
    },
    {
      id: 'heterotrophy', group: 'imprint2', groupTitle: '代谢印记', name: '高能有性异养',
      mods: { armyPowerMult: 1.10, huntMult: 1.14, gatherClickMult: 1.12 }
    }
  ];

  const SPECIES_BY_ID = Object.fromEntries(SPECIES_CATALOG.map(s => [s.id, s]));
  const GENERA_BY_ID = Object.fromEntries(GENERA.map(g => [g.id, g]));
  const HABITAT_BY_ID = Object.fromEntries(HABITAT_OPTIONS.map(h => [h.id, h]));
  const IMPRINT_BY_ID = Object.fromEntries(EARLY_IMPRINTS.map(i => [i.id, i]));

  function toId(x) {
    if (!x) return '';
    return typeof x === 'string' ? x : (x.speciesId || x.id || '');
  }

  function isAquaticSpecies(x) { return AQUATIC_SET.has(toId(x)); }
  function isFungiSpecies(x) { return FUNGI_SET.has(toId(x)); }
  function isCarnivoreSpecies(x) { return CARNIVORE_SET.has(toId(x)); }
  function isPlantSpecies(x) { return PLANT_SET.has(toId(x)); }
  function isAvianSpecies(x) { return AVIAN_SET.has(toId(x)); }
  function isSwarmSpecies(x) { return SWARM_SET.has(toId(x)); }

  function getCladeRuleId(speciesId) {
    if (FUNGI_SET.has(speciesId)) return 'fungi_compost';
    if (CARNIVORE_SET.has(speciesId)) return 'carnivore_hunt';
    if (PLANT_SET.has(speciesId)) return 'plant_photosyn';
    if (SWARM_SET.has(speciesId)) return 'insectoid_swarm';
    if (AVIAN_SET.has(speciesId)) return 'avian_sky';
    return 'standard';
  }

  function getRecommendedHabitat(spOrId) {
    const sp = typeof spOrId === 'string' ? SPECIES_BY_ID[spOrId] : spOrId;
    if (!sp) return 'valley';
    if (isAquaticSpecies(sp.id)) return 'coastal';
    if (sp.id === 'cactoid') return 'desert';
    if (sp.id === 'homo_borealis' || sp.id === 'lichenoid') return 'taiga';
    if (sp.id === 'lupine' || sp.id === 'felid') return 'savanna';
    if (sp.id === 'gecko') return 'highland';
    return 'valley';
  }

  function getCandidatesForEvolution(kingdom, medium, genusId) {
    return SPECIES_CATALOG.filter(sp => {
      const g = GENERA_BY_ID[sp.genusId];
      if (kingdom && g.kingdom !== kingdom) return false;
      if (medium === 'ocean' && !isAquaticSpecies(sp.id)) return false;
      if (medium === 'land' && isAquaticSpecies(sp.id)) return false;
      if (genusId && sp.genusId !== genusId) return false;
      return true;
    });
  }

  function pct(mult) {
    const d = Math.round((mult - 1) * 100);
    return (d >= 0 ? '+' : '') + d + '%';
  }

  function formatModPatch(patch, isAq) {
    if (!patch) return '';
    const parts = [];
    const L = isAq ? {
      food: '藻贝产粮', farm: '藻田效率', hunt: '深海捕捞', lumber: '巨藻采割',
      stone: '玄武采掘', ore: '热泉采矿', coal: '硫碳采掘', gold: '珠贝税收',
      know: '铭典与博物', craft: '深海精炼', metal: '合金冶铸', glass: '晶镜熔铸',
      fireCost: '高温热泉设施造价', winter: '寒流', drought: '贫流期', sunny: '清流暖季',
      rain: '浊流期', build: '营建造价', stoneBuild: '玄武建造耗料', cap: '礁窖仓容'
    } : {
      food: '食源产出', farm: '农田效率', hunt: '渔猎产出', lumber: '林木采伐',
      stone: '采石产出', ore: '金属采矿', coal: '煤炭采掘', gold: '金币税收',
      know: '知识与科学', craft: '手工精炼', metal: '金属冶锻', glass: '织物与玻璃',
      fireCost: '高温冶炼设施造价', winter: '冬季', drought: '干旱', sunny: '晴朗天气',
      rain: '阴雨天气', build: '建筑造价', stoneBuild: '建筑石料花费', cap: '物理仓容池'
    };

    if (patch.allProdMult && patch.allProdMult !== 1) parts.push(`全文明产出 ${pct(patch.allProdMult)}`);
    if (patch.foodMult && patch.foodMult !== 1) parts.push(`${L.food} ${pct(patch.foodMult)}`);
    if (patch.farmMult && patch.farmMult !== 1) parts.push(`${L.farm} ${pct(patch.farmMult)}`);
    if (patch.huntMult && patch.huntMult !== 1) parts.push(`${L.hunt} ${pct(patch.huntMult)}`);
    if (patch.lumberMult && patch.lumberMult !== 1) parts.push(`${L.lumber} ${pct(patch.lumberMult)}`);
    if (patch.stoneMult && patch.stoneMult !== 1) parts.push(`${L.stone} ${pct(patch.stoneMult)}`);
    if (patch.oreMult && patch.oreMult !== 1) parts.push(`${L.ore} ${pct(patch.oreMult)}`);
    if (patch.coalMult && patch.coalMult !== 1) parts.push(`${L.coal} ${pct(patch.coalMult)}`);
    if (patch.goldMult && patch.goldMult !== 1) parts.push(`${L.gold} ${pct(patch.goldMult)}`);
    if (patch.knowledgeMult && patch.knowledgeMult !== 1) parts.push(`${L.know} ${pct(patch.knowledgeMult)}`);
    if (patch.gatherClickMult && patch.gatherClickMult !== 1) parts.push(`亲手采集 ${pct(patch.gatherClickMult)}`);
    if (patch.workerEffMult && patch.workerEffMult !== 1) parts.push(`单人劳效 ${pct(patch.workerEffMult)}`);
    if (patch.craftMult && patch.craftMult !== 1) parts.push(`${L.craft} ${pct(patch.craftMult)}`);
    if (patch.metalCraftMult && patch.metalCraftMult !== 1) parts.push(`${L.metal} ${pct(patch.metalCraftMult)}`);
    if (patch.glassCraftMult && patch.glassCraftMult !== 1) parts.push(`${L.glass} ${pct(patch.glassCraftMult)}`);
    if (patch.buildCostMult && patch.buildCostMult !== 1) parts.push(`${L.build} ${pct(patch.buildCostMult)}`);
    if (patch.stoneBuildCostMult && patch.stoneBuildCostMult !== 1) parts.push(`${L.stoneBuild} ${pct(patch.stoneBuildCostMult)}`);
    if (patch.techCostMult && patch.techCostMult !== 1) parts.push(`科技花费 ${pct(patch.techCostMult)}`);
    if (patch.fireSmeltCostMult && patch.fireSmeltCostMult !== 1) parts.push(`${L.fireCost} ${pct(patch.fireSmeltCostMult)}`);
    if (patch.costScaleDelta) parts.push(`建筑蠕变 ${patch.costScaleDelta > 0 ? '+' : ''}${patch.costScaleDelta.toFixed(2)}`);
    if (patch.capMult && patch.capMult !== 1) parts.push(`${L.cap} ${pct(patch.capMult)}`);
    if (patch.knowledgeCapMult && patch.knowledgeCapMult !== 1) parts.push(`${L.know}上限 ${pct(patch.knowledgeCapMult)}`);
    if (patch.housingCapMult && patch.housingCapMult !== 1) parts.push(`住房人口上限 ${pct(patch.housingCapMult)}`);
    if (patch.popGrowthMult && patch.popGrowthMult !== 1) parts.push(`人口增长 ${pct(patch.popGrowthMult)}`);
    if (patch.foodConsumeMult && patch.foodConsumeMult !== 1) parts.push(`人口口粮消耗 ${pct(patch.foodConsumeMult)}`);
    if (patch.spoilageMult && patch.spoilageMult !== 1) parts.push(`余粮腐败 ${pct(patch.spoilageMult)}`);
    if (patch.queueCapBonus) parts.push(`建造队列 +${patch.queueCapBonus}`);
    if (patch.queueSpeedMult && patch.queueSpeedMult !== 1) parts.push(`队列建造速度 ${pct(patch.queueSpeedMult)}`);
    if (patch.armyPowerMult && patch.armyPowerMult !== 1) parts.push(`全军战力 ${pct(patch.armyPowerMult)}`);
    if (patch.raidLossMult && patch.raidLossMult !== 1) parts.push(`遭袭战损 ${pct(patch.raidLossMult)}`);
    if (patch.raidLootMult && patch.raidLootMult !== 1) parts.push(`突袭战利品 ${pct(patch.raidLootMult)}`);
    if (patch.raidWarnMult && patch.raidWarnMult > 1) parts.push(`袭扰预警 ×${patch.raidWarnMult}`);
    if (patch.scoutSpeedMult && patch.scoutSpeedMult !== 1) parts.push(`勘探速度 ${pct(patch.scoutSpeedMult)}`);
    if (patch.tradeVolumeMult && patch.tradeVolumeMult !== 1) parts.push(`商帮运量 ${pct(patch.tradeVolumeMult)}`);
    if (patch.tradeDiscountMult && patch.tradeDiscountMult !== 1) parts.push(`市场采购价 ${pct(patch.tradeDiscountMult)}`);
    if (patch.moraleBonus) parts.push(`基础士气 ${patch.moraleBonus > 0 ? '+' : ''}${patch.moraleBonus}%`);
    if (patch.overcrowdMoralePenaltyMult && patch.overcrowdMoralePenaltyMult < 1) parts.push(`拥挤士气压力 ${pct(patch.overcrowdMoralePenaltyMult)}`);
    if (patch.winterPenaltyMult && patch.winterPenaltyMult !== 1) parts.push(`${L.winter}减产幅度 ${pct(patch.winterPenaltyMult)}`);
    if (patch.winterStormProdMult && patch.winterStormProdMult !== 1) parts.push(`${L.winter}与恶劣工况产出 ${pct(patch.winterStormProdMult)}`);
    if (patch.sunnyDayProdMult && patch.sunnyDayProdMult !== 1) parts.push(`${L.sunny}产出 ${pct(patch.sunnyDayProdMult)}`);
    if (patch.sunnyFoodConsumeMult && patch.sunnyFoodConsumeMult !== 1) parts.push(`${L.sunny}口粮消耗 ${pct(patch.sunnyFoodConsumeMult)}`);
    if (patch.droughtFoodConsumeMult && patch.droughtFoodConsumeMult !== 1) parts.push(`${L.drought}口粮消耗 ${pct(patch.droughtFoodConsumeMult)}`);
    if (patch.cloudyRainProdMult && patch.cloudyRainProdMult !== 1) parts.push(`${L.rain}产出 ${pct(patch.cloudyRainProdMult)}`);
    if (patch.rainProdMult && patch.rainProdMult !== 1) parts.push(`${L.rain}产出 ${pct(patch.rainProdMult)}`);
    if (patch.weatherPenaltyMult && patch.weatherPenaltyMult !== 1) parts.push(`恶劣环境减益 ${pct(patch.weatherPenaltyMult)}`);
    if (patch.summerProdBonus) parts.push(`暖季产出 +${Math.round(patch.summerProdBonus * 100)}%`);
    if (patch.droughtChanceBonus) parts.push(`${L.drought}频次 +${Math.round(patch.droughtChanceBonus * 100)}%`);
    if (patch.winterExtraCold) parts.push(`${L.winter}寒潮偏重`);
    if (patch.snowImmune) parts.push(`免疫${L.winter}减速`);
    if (patch.winterImmune) parts.push(`免疫${L.winter}减产`);
    if (patch.droughtImmune) parts.push(`免疫${L.drought}减产`);
    if (patch.rainMoraleImmune) parts.push(`免疫${L.rain}士气减益`);
    if (patch.terrainPenaltyImmune) parts.push('免疫不利地形减产');

    return parts.join(' · ');
  }

  function createBaseModifiers() {
    return {
      allProdMult: 1.0,
      foodMult: 1.0,
      farmMult: 1.0,
      huntMult: 1.0,
      huntBuildingMult: 1.0,
      lumberMult: 1.0,
      stoneMult: 1.0,
      fursMult: 1.0,
      oreMult: 1.0,
      coalMult: 1.0,
      goldMult: 1.0,
      knowledgeMult: 1.0,
      gatherClickMult: 1.0,
      workerEffMult: 1.0,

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
      queueCapBonus: 0,
      queueSpeedMult: 1.0,

      armyPowerMult: 1.0,
      raidLossMult: 1.0,
      raidLootMult: 1.0,
      raidWarnMult: 1.0,
      scoutSpeedMult: 1.0,
      tradeDiscountMult: 1.0,
      tradeVolumeMult: 1.0,
      freeTradeRoutes: 0,

      moraleBonus: 0,
      overcrowdMoralePenaltyMult: 1.0,
      soldierMoralePenaltyMult: 1.0,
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
      rainMoraleImmune: false,
      terrainPenaltyImmune: false,

      compostMode: false,
      lumberFoodPerWorker: 0,
      quarryFoodPerWorker: 0,
      guardFoodPerFreeSoldier: 0,
      guardFursPerFreeSoldier: 0,
      sunnySeasonProdMult: 1.0,
      dimSeasonProdMult: 1.0,
      sappyStonePerPop: 0,
      sappyStoneBase: 0,

      // 星球地质词缀附加参数
      nodeMults: {},
      ecoBiomassRegenMult: 1.0,
      ecoHydroDrainMult: 1.0,
      ecoAtmoDrainMult: 1.0
    };
  }

  const MULT_KEYS = new Set([
    'allProdMult', 'foodMult', 'farmMult', 'huntMult', 'huntBuildingMult',
    'lumberMult', 'stoneMult', 'fursMult', 'oreMult', 'coalMult', 'goldMult',
    'knowledgeMult', 'gatherClickMult', 'workerEffMult', 'craftMult', 'craftSpeedMult',
    'metalCraftMult', 'glassCraftMult', 'buildCostMult', 'stoneBuildCostMult',
    'techCostMult', 'fireSmeltCostMult', 'capMult', 'knowledgeCapMult', 'housingCapMult',
    'popGrowthMult', 'foodConsumeMult', 'spoilageMult', 'queueSpeedMult',
    'armyPowerMult', 'raidLossMult', 'raidLootMult', 'raidWarnMult', 'scoutSpeedMult',
    'tradeDiscountMult', 'tradeVolumeMult', 'overcrowdMoralePenaltyMult', 'soldierMoralePenaltyMult',
    'winterStormProdMult', 'sunnyDayProdMult', 'sunnyFoodConsumeMult',
    'droughtFoodConsumeMult', 'cloudyRainProdMult', 'rainProdMult',
    'winterPenaltyMult', 'weatherPenaltyMult', 'sunnySeasonProdMult', 'dimSeasonProdMult',
    'ecoBiomassRegenMult', 'ecoHydroDrainMult', 'ecoAtmoDrainMult'
  ]);

  const ADD_KEYS = new Set([
    'costScaleDelta', 'queueCapBonus', 'freeTradeRoutes', 'moraleBonus',
    'summerProdBonus', 'droughtChanceBonus', 'lumberFoodPerWorker',
    'quarryFoodPerWorker', 'guardFoodPerFreeSoldier', 'guardFursPerFreeSoldier',
    'sappyStonePerPop', 'sappyStoneBase'
  ]);

  const BOOL_OR_KEYS = new Set([
    'winterExtraCold', 'snowImmune', 'winterImmune', 'droughtImmune',
    'rainMoraleImmune', 'terrainPenaltyImmune', 'compostMode'
  ]);

  function applyModPatch(target, patch) {
    if (!patch) return;
    for (const [k, v] of Object.entries(patch)) {
      if (MULT_KEYS.has(k)) target[k] *= v;
      else if (ADD_KEYS.has(k)) target[k] += v;
      else if (BOOL_OR_KEYS.has(k)) target[k] = target[k] || Boolean(v);
    }
  }

  function normalizeOrigin(raw) {
    const src = raw && typeof raw === 'object' ? raw : {};
    const sp = SPECIES_BY_ID[src.speciesId] || SPECIES_BY_ID.homo_sapiens;
    const genus = GENERA_BY_ID[sp.genusId] || GENERA[0];
    const hab = HABITAT_BY_ID[src.habitat] || HABITAT_BY_ID[getRecommendedHabitat(sp)] || HABITAT_OPTIONS[0];
    const seed = typeof src.planetSeed === 'number' && isFinite(src.planetSeed) ? Math.floor(src.planetSeed) : 104729;
    const affix = (src.planetAffixId && EVO.AFFIX_BY_ID[src.planetAffixId])
      ? EVO.AFFIX_BY_ID[src.planetAffixId]
      : EVO.seededPick(seed, EVO.PLANET_AFFIXES);
    const imprints = Array.isArray(src.imprints)
      ? [...new Set(src.imprints.filter(id => !!IMPRINT_BY_ID[id]))]
      : [];
    const isAq = isAquaticSpecies(sp.id);
    return {
      speciesId: sp.id,
      speciesName: sp.name,
      genusId: genus.id,
      genusName: genus.name,
      kingdom: genus.kingdom,
      habitat: hab.id,
      habitatName: isAq ? hab.oceanName : hab.name,
      habitatBiome: hab.evolveBiome,
      planetAffixId: affix.id,
      planetAffixName: isAq ? affix.oceanName : affix.name,
      imprints,
      planetSeed: seed,
      source: src.source || 'evolution'
    };
  }

  function computeTraitProfile(rawOrigin) {
    const origin = normalizeOrigin(rawOrigin);
    const sp = SPECIES_BY_ID[origin.speciesId];
    const genus = GENERA_BY_ID[sp.genusId];
    const hab = HABITAT_BY_ID[origin.habitat];
    const affix = EVO.AFFIX_BY_ID[origin.planetAffixId] || EVO.PLANET_AFFIXES[0];
    const isAquatic = isAquaticSpecies(sp.id);
    const cladeRuleId = getCladeRuleId(sp.id);
    const cladeRule = CLADE_RULES[cladeRuleId];

    const mods = createBaseModifiers();
    const activeEffectsList = [];

    // 1. 生态类群规则改写
    applyModPatch(mods, cladeRule);
    activeEffectsList.push({
      source: '生态机制',
      name: isAquatic ? cladeRule.oceanName : cladeRule.name,
      desc: isAquatic ? cladeRule.oceanSummary : cladeRule.summary,
      tone: 'rule'
    });

    // 2. 水栖栖息地底层法则
    if (isAquatic) {
      applyModPatch(mods, AQUATIC_HABITAT_RULE);
      activeEffectsList.push({
        source: '深海法则',
        name: AQUATIC_HABITAT_RULE.name,
        desc: AQUATIC_HABITAT_RULE.summary,
        tone: 'env'
      });
    }

    // 3. 类群共性
    applyModPatch(mods, genus.mods);
    activeEffectsList.push({
      source: '类群共性',
      name: genus.sharedTraitName,
      desc: formatModPatch(genus.mods, isAquatic),
      tone: 'pos'
    });

    // 4. 物种 2 正 + 1 负特质
    for (const tr of sp.traits) {
      applyModPatch(mods, tr.mods);
      activeEffectsList.push({
        source: tr.tone === 'neg' ? '种族短板' : '种族优点',
        name: tr.name,
        desc: formatModPatch(tr.mods, isAquatic),
        tone: tr.tone
      });
    }

    // 5. 落脚地形
    applyModPatch(mods, hab.mods);
    let habDesc = formatModPatch(hab.mods, isAquatic);
    if (hab.penaltyMods) {
      if (!mods.terrainPenaltyImmune) {
        applyModPatch(mods, hab.penaltyMods);
        habDesc += '；' + formatModPatch(hab.penaltyMods, isAquatic);
      } else {
        habDesc += '（双手灵巧免疫地形减益）';
      }
    }
    activeEffectsList.push({
      source: '落脚群系',
      name: isAquatic ? hab.oceanName : hab.name,
      desc: habDesc,
      tone: 'env'
    });

    // 6. 星球地质词缀
    applyModPatch(mods, affix.mods);
    if (affix.nodeMults) mods.nodeMults = Object.assign({}, affix.nodeMults);
    if (affix.ecoBiomassRegenMult) mods.ecoBiomassRegenMult *= affix.ecoBiomassRegenMult;
    if (affix.ecoHydroDrainMult) mods.ecoHydroDrainMult *= affix.ecoHydroDrainMult;
    if (affix.ecoAtmoDrainMult) mods.ecoAtmoDrainMult *= affix.ecoAtmoDrainMult;
    activeEffectsList.push({
      source: '星球地质',
      name: isAquatic ? affix.oceanName : affix.name,
      desc: affix.desc,
      tone: 'env'
    });

    // 7. 史前演化印记
    for (const impId of origin.imprints) {
      const imp = IMPRINT_BY_ID[impId];
      if (!imp) continue;
      applyModPatch(mods, imp.mods);
      activeEffectsList.push({
        source: imp.groupTitle,
        name: imp.name,
        desc: formatModPatch(imp.mods, isAquatic),
        tone: 'pos'
      });
    }

    return {
      origin,
      species: sp,
      genus,
      habitat: hab,
      planetAffix: affix,
      isAquatic,
      cladeRuleId,
      cladeRule,
      mods,
      activeEffectsList
    };
  }

  return {
    KINGDOM_NAMES,
    CLADE_RULES,
    AQUATIC_HABITAT_RULE,
    GENERA,
    SPECIES_CATALOG,
    HABITAT_OPTIONS,
    EARLY_IMPRINTS,
    SPECIES_BY_ID,
    GENERA_BY_ID,
    HABITAT_BY_ID,
    IMPRINT_BY_ID,
    isAquaticSpecies,
    isFungiSpecies,
    isCarnivoreSpecies,
    isPlantSpecies,
    isAvianSpecies,
    isSwarmSpecies,
    getCladeRuleId,
    getRecommendedHabitat,
    getCandidatesForEvolution,
    formatModPatch,
    normalizeOrigin,
    computeTraitProfile
  };
});
