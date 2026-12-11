// 星火 Sim Core V3 · Era 0 史前演化（分子汤 → 细胞结构 → 生态介质与体构分叉 → 神经觉醒）与星球地质词缀生成器
// 0 DOM / 0 WebGL / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.evolution = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // 1. 细胞基础设施（可重复建造，带温和指数蠕变，前期 3-6 分钟强点击+自动化正反馈）
  const EVO_STRUCTURES = [
    {
      id: 'membrane',
      name: '磷脂细胞膜',
      desc: '包裹化学反应腔室，每层扩展 RNA 储量上限 (+26)',
      baseCost: { rna: 6 },
      scale: 1.30,
      effectType: 'rna_cap',
      baseValue: 26,
      unlockStep: 0
    },
    {
      id: 'organelles',
      name: '核糖体与细胞器',
      desc: '自动催化合成 RNA 链（+1.25/s，进化高能异养后升至 +2.1/s）',
      baseCost: { rna: 12, dna: 3 },
      scale: 1.35,
      effectType: 'rna_rate',
      baseValue: 1.25,
      unlockStep: 0
    },
    {
      id: 'eukaryote',
      name: '真核双层核膜',
      desc: '稳定保存长链遗传信息，每座扩展 DNA 储量上限 (+34)',
      baseCost: { rna: 18, dna: 10 },
      scale: 1.32,
      effectType: 'dna_cap',
      baseValue: 34,
      unlockStep: 1
    },
    {
      id: 'nucleus',
      name: '转录细胞核',
      desc: '将游离 RNA 自动转录固化为 DNA（-1.5 RNA/s → +0.95 DNA/s）',
      baseCost: { rna: 24, dna: 12 },
      scale: 1.36,
      effectType: 'dna_rate',
      baseValue: 0.95,
      rnaConsume: 1.5,
      unlockStep: 1
    },
    {
      id: 'mitochondria',
      name: '线粒体供能体',
      desc: '能量代谢跃迁：每座放大细胞膜与核膜容量 +38%、转录效率 +22%',
      baseCost: { rna: 44, dna: 24 },
      scale: 1.40,
      effectType: 'mito_boost',
      baseValue: 0.38,
      unlockStep: 2
    }
  ];

  // 2. 演化里程碑与分叉树（仅作用于 Era 0 细胞期节奏并决定物种谱系方向，不向 Era 1–3 携带跨时代加成）
  const EVO_BRANCHES = [
    // Step 0 -> 1: 膜结构分化（仅影响 Era 0 细胞期手点 vs 上限节奏）
    {
      id: 'fluid_membrane',
      step: 0,
      nextStep: 1,
      group: 'evo_step0',
      name: '柔韧脂质外膜',
      desc: '仅 Era 0 生效：手动合成 RNA +45%，核糖体产 RNA +20%（快节奏主动演化）',
      cost: { dna: 14 },
      evoPerk: 'fluid_membrane'
    },
    {
      id: 'silicate_wall',
      step: 0,
      nextStep: 1,
      group: 'evo_step0',
      name: '硅质硬壳包被',
      desc: '仅 Era 0 生效：RNA 与 DNA 上限 +30%（稳健挂机蓄能）',
      cost: { dna: 14 },
      evoPerk: 'silicate_wall'
    },

    // Step 1 -> 2: 能量代谢跃迁（仅影响 Era 0 细胞期转录效率并解锁线粒体）
    {
      id: 'chemosynthesis',
      step: 1,
      nextStep: 2,
      group: 'evo_step1',
      name: '化能自养代谢',
      desc: '仅 Era 0 生效：细胞核转录耗 RNA -25%，线粒体容积加成提升',
      cost: { dna: 32 },
      evoPerk: 'chemosynthesis'
    },
    {
      id: 'heterotrophy',
      step: 1,
      nextStep: 2,
      group: 'evo_step1',
      name: '有性繁殖与高能异养',
      desc: '仅 Era 0 生效：核糖体产 RNA 跃升至 +2.1/s，大幅加快 DNA 累积',
      cost: { dna: 32 },
      evoPerk: 'heterotrophy'
    },

    // Step 2 -> 3: 生物界大分叉（3 选 1：动物 / 植物 / 真菌）
    {
      id: 'kingdom_animal',
      step: 2,
      nextStep: 3,
      group: 'kingdom',
      name: '细胞吞噬 · 动物界',
      desc: '发展神经运动与主动捕食，通向类人、兽类、爬行、飞翼、节肢或深海智慧族',
      cost: { dna: 60 },
      sets: { kingdom: 'animal' }
    },
    {
      id: 'kingdom_plant',
      step: 2,
      nextStep: 3,
      group: 'kingdom',
      name: '叶绿体共生 · 植物界',
      desc: '发展光合节律与树脂矿化，口粮需求低且根系自动析出硬材',
      cost: { dna: 60 },
      sets: { kingdom: 'plant' }
    },
    {
      id: 'kingdom_fungi',
      step: 2,
      nextStep: 3,
      group: 'kingdom',
      name: '几丁质菌丝 · 真菌界',
      desc: '发展腐殖分解闭环，林木与石料采掘直接产出养分',
      cost: { dna: 60 },
      sets: { kingdom: 'fungi' }
    },

    // Step 3 -> 4: 生态介质分叉（陆栖 vs 水栖）
    {
      id: 'medium_land',
      step: 3,
      nextStep: 4,
      group: 'medium',
      name: '登陆气呼吸 · 陆栖谱系',
      desc: '适应陆表河谷、森林、高地与大气气象循环',
      cost: { dna: 88 },
      sets: { medium: 'land' }
    },
    {
      id: 'medium_ocean',
      step: 3,
      nextStep: 4,
      group: 'medium',
      name: '深海热泉鳃 · 水栖谱系',
      desc: '依托深海热泉压差与洋流涡轮，免疫浊流贫流减益（仅动物/植物可选）',
      cost: { dna: 88 },
      reqKingdom: ['animal', 'plant'],
      sets: { medium: 'ocean' }
    },

    // Step 4 -> 5: 纲属体构分化（依据 kingdom + medium 零剧透过滤显示）
    {
      id: 'body_humanoid',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '直立灵巧肢 · 类人支系',
      desc: '演化方向：人类 / 冰原人（泛用创造与耐寒采矿）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'humanoid' }
    },
    {
      id: 'body_carnivora',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '敏锐掠食爪 · 兽类支系',
      desc: '演化方向：狼族 / 猫族（围猎蓄牧替代标准农耕，卫士巡猎供粮）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'carnivora' }
    },
    {
      id: 'body_reptilian',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '厚鳞变温躯 · 爬行支系',
      desc: '演化方向：壁虎族 / 陆龟族（省粮重甲与矿岩专精）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'reptilian' }
    },
    {
      id: 'body_avian',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '中空滑翔翼 · 鸟类支系',
      desc: '演化方向：鸦族 / 翼龙族（免费商帮运力与勘探加速）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'avian' }
    },
    {
      id: 'body_insectoid',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '外骨骼集群 · 节肢支系',
      desc: '演化方向：蚁族 / 螳螂族 / 蛛族（高人口密度集群或镰刀捕食）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'insectoid' }
    },
    {
      id: 'body_amphibian',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '湿皮共生体 · 两栖支系',
      desc: '演化方向：绿螈族（晴日共生省粮与水陆商贸通达）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'land' },
      sets: { genusId: 'amphibian' }
    },
    {
      id: 'body_aquatic_animal',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '多腕与声呐 · 水栖智慧系',
      desc: '演化方向：章鱼族 / 乌贼族 / 蟹族 / 鲸豚族（全线深海热泉与洋流体系）',
      cost: { dna: 118 },
      req: { kingdom: 'animal', medium: 'ocean' },
      sets: { genusId: 'aquatic_symbiotic' }
    },
    {
      id: 'body_plant_land',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '维管木质根 · 陆生植物系',
      desc: '演化方向：巨木族 / 仙人掌族 / 捕蝇草族',
      cost: { dna: 118 },
      req: { kingdom: 'plant', medium: 'land' },
      sets: { genusId: 'plant' }
    },
    {
      id: 'body_plant_ocean',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '巨型气囊叶 · 海底藻林系',
      desc: '演化方向：巨藻族（海底森林光合与洋流感知）',
      cost: { dna: 118 },
      req: { kingdom: 'plant', medium: 'ocean' },
      sets: { genusId: 'plant' }
    },
    {
      id: 'body_fungi',
      step: 4,
      nextStep: 5,
      group: 'genus',
      name: '地下菌网体 · 真菌谱系',
      desc: '演化方向：地衣族 / 菌网族 / 伞菌族（腐殖分解闭环与耐受极境）',
      cost: { dna: 118 },
      req: { kingdom: 'fungi', medium: 'land' },
      sets: { genusId: 'fungi' }
    }
  ];

  // Step 5 -> 神经觉醒（进入 Era 1）消耗
  const AWAKEN_COST = { rna: 150, dna: 160 };

  // 3. 星球地质矿脉词缀（8 种硬科幻行星地质特征，影响地貌节点产率与副产率）
  const PLANET_AFFIXES = [
    {
      id: 'rich_copper_crust',
      name: '富铜地壳带',
      oceanName: '富铜黑烟囱带',
      desc: '地壳铜脉富集（铜矿与矿井 +24%），但表层黏土略稀（黏土 -10%）',
      mods: { oreMult: 1.18 },
      nodeMults: { copper: 1.24, clay: 0.90 }
    },
    {
      id: 'magnetic_iron_core',
      name: '高密磁铁地核',
      oceanName: '高密磁铁洋壳',
      desc: '重金属沉积丰富（铁矿 +26%、高炉钢 +10%），重型建筑石料耗费 +6%',
      mods: { oreMult: 1.12, metalCraftMult: 1.10, stoneBuildCostMult: 1.06 },
      nodeMults: { iron_ore: 1.26 }
    },
    {
      id: 'kaolin_alluvium',
      name: '高岭黏土河谷',
      oceanName: '硅藻软泥盆地',
      desc: '冲积黏土与硅砂极丰富（黏土 +30%、硅砂 +25%），陶砖与光学玻璃起跳极快',
      mods: { glassCraftMult: 1.14 },
      nodeMults: { clay: 1.30, silica: 1.25 }
    },
    {
      id: 'ancient_carbon_basin',
      name: '古生代富煤盆地',
      oceanName: '深海甲烷硫碳带',
      desc: '碳氢/煤层厚重（采煤 +28%、焦油副产 +20%），大气负载恢复略慢',
      mods: { coalMult: 1.28 },
      nodeMults: { coal: 1.28, tar: 1.20 },
      ecoAtmoDrainMult: 1.10
    },
    {
      id: 'quartz_prism_ridge',
      name: '石英晶体山脊',
      oceanName: '海底晶石海脊',
      desc: '硅砂与天然晶体遍布（硅砂 +35%、观象科研 +12%），木材偏少 -8%',
      mods: { knowledgeMult: 1.12, lumberMult: 0.92 },
      nodeMults: { silica: 1.35, stone: 1.14 }
    },
    {
      id: 'tin_placer_delta',
      name: '古河锡砂三角洲',
      oceanName: '洋流重砂海扇',
      desc: '冲积锡砂与商运河道交错（锡砂 +32%、商运 +14%）',
      mods: { tradeVolumeMult: 1.14 },
      nodeMults: { tin: 1.32, copper: 1.10 }
    },
    {
      id: 'lush_biosphere',
      name: '高氧丰饶生物圈',
      oceanName: '富营养涌升流海',
      desc: '生物量恢复极快（地表肥力回复 +30%、食源与木材 +14%），金属矿脉偏深 -8%',
      mods: { foodMult: 1.14, lumberMult: 1.14, oreMult: 0.92 },
      ecoBiomassRegenMult: 1.30
    },
    {
      id: 'geothermal_rift',
      name: '活跃地热裂谷',
      oceanName: '超临界热泉洋脊',
      desc: '天然地热压差丰沛（冶炼与精制 +12%、水文/热能负载抗性提升），轻微地质震动令建筑造价 +4%',
      mods: { craftMult: 1.12, buildCostMult: 1.04 },
      nodeMults: { copper: 1.12, iron_ore: 1.12 },
      ecoHydroDrainMult: 0.85
    }
  ];

  const EVO_STRUCT_BY_ID = Object.fromEntries(EVO_STRUCTURES.map(s => [s.id, s]));
  const EVO_BRANCH_BY_ID = Object.fromEntries(EVO_BRANCHES.map(b => [b.id, b]));
  const AFFIX_BY_ID = Object.fromEntries(PLANET_AFFIXES.map(a => [a.id, a]));

  function seededPick(seed, list) {
    const s = Math.abs(Math.floor(Number(seed) || 104729));
    return list[s % list.length];
  }

  return {
    EVO_STRUCTURES,
    EVO_BRANCHES,
    AWAKEN_COST,
    PLANET_AFFIXES,
    EVO_STRUCT_BY_ID,
    EVO_BRANCH_BY_ID,
    AFFIX_BY_ID,
    seededPick
  };
});
