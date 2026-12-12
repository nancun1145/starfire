// 星火 Sim Core V3 · Era 0 史前演化完整纯逻辑数据源
// 深度学习并纯逻辑重构自原版《星火》史前设计（docs/EVOLUTION_DESIGN.md & js/game.js）：
// - 5 阶生物资源（RNA → DNA → 蛋白质 → ATP → 生物质，按生物界动态命名）
// - 3 阶多形态身体构造（37 座结构 × 8 大形态域，前代自动固化为底层基础永久生效）
// - 97 个数据驱动古生物进化节点（40 亿年前冥古宙 → 新生代，含 13 组互斥分叉与 23 个终点物种 isLeaf）
// - 6 场地质大灭绝危机（氧气危机 / 全球冰封 / 奥陶纪冰期 / 泥盆纪海洋缺氧 / 二叠纪大灭绝 / 白垩纪小行星，含路线专属变体）
// - 3 大自由基因通道 + 天敌袭扰与自动防卫 + 6 项三选一生态事件 + 8 种星球地质词缀
//
// 严格遵守两条架构铁律：
// 1) 细胞期初期（形成细胞 → 合成蛋白质/DNA 复制 → 免疫/游动 → 真核细胞 → 有氧呼吸）全物种 100% 一致，无早熟印记分叉；
// 2) Era 0 所有节点加成、危机适应与基因加点仅在 Era 0 生效，进入 Era 1 后文明特质 100% 仅取决于最终定型物种（及其地形与地质词缀）！
// 0 DOM / 0 WebGL / 0 Audio / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.evolution = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // =========================================================================
  // 1. 5 阶生物资源定义（随进化节点渐进解锁，按生物界动态换称）
  // =========================================================================
  const EVO_RESOURCES = [
    { id: 'rna',     name: 'RNA',    sub: '基础遗传', baseCap: 60 },
    { id: 'dna',     name: 'DNA',    sub: '稳定基因', baseCap: 35 },
    { id: 'protein', name: '蛋白质', sub: '身体材料', baseCap: 40 },
    { id: 'atp',     name: 'ATP',    sub: '细胞能量', baseCap: 55 },
    { id: 'biomass', name: '生物质', sub: '血肉组织', baseCap: 60 }
  ];
  const EVO_RES_BY_ID = Object.fromEntries(EVO_RESOURCES.map(r => [r.id, r]));

  function getEvoResourceSub(resId, kingdom, isMulticell) {
    const base = EVO_RES_BY_ID[resId] ? EVO_RES_BY_ID[resId].sub : '';
    if (!isMulticell) return base;
    if (resId === 'biomass') {
      if (kingdom === 'plant') return '枝叶组织';
      if (kingdom === 'fungi') return '菌丝实体';
      return '血肉组织';
    }
    if (resId === 'atp') {
      if (kingdom === 'plant') return '光合能量';
      if (kingdom === 'fungi') return '代谢能量';
      return '身体能量';
    }
    if (resId === 'protein') {
      if (kingdom === 'plant') return '植物蛋白';
      if (kingdom === 'fungi') return '分解酶蛋白';
      return '身体材料';
    }
    return base;
  }

  // =========================================================================
  // 2. 3 阶多形态身体构造（37 座结构 × 8 大形态域）
  //    跨阶时前代已建构造自动固化为「底层基础」，产出/上限/基因点/防卫永久保留，新躯体从 0 起步！
  // =========================================================================
  const STRUCTURE_REALM_TITLES = {
    cell:         { tier: 1, title: '细胞构造',     hint: '搭建单细胞基础结构，积累 RNA / DNA / 蛋白质 / ATP' },
    animal_early: { tier: 2, title: '多细胞早期躯体', hint: '进入多细胞时代！旧细胞构造已固化为底层基础，从头搭建动物躯体' },
    plant_early:  { tier: 2, title: '藻植早期构造',  hint: '进入多细胞藻植时代！旧细胞构造已固化，从头生长植物组织' },
    fungi_early:  { tier: 2, title: '菌丝网络构造',  hint: '进入菌丝时代！旧细胞构造已固化，从头织就分解菌网' },
    animal_land:  { tier: 3, title: '陆地进阶躯体',  hint: '踏上陆地新纪元！前代结构已固化，从头塑造陆生体格' },
    animal_sea:   { tier: 3, title: '海洋进阶躯体',  hint: '称霸海洋新纪元！前代结构已固化，从头强化水栖机能' },
    plant_adv:    { tier: 3, title: '进阶植物构造',  hint: '步入高阶植物时代！前代组织已固化，打造维管与感知网' },
    fungi_adv:    { tier: 3, title: '进阶真菌构造',  hint: '步入林下真菌时代！前代菌丝已固化，筑起巨型分解网' }
  };

  const EVO_STRUCTURES = [
    // ---------- Tier 1 · 单细胞构造（7 座） ----------
    {
      id: 'membrane', eraTier: 1, realm: 'cell',
      name: '细胞膜', tag: '上限',
      desc: '把细胞包起来，大幅扩展遗传物质容积。',
      baseCost: { rna: 14 }, scale: 1.26,
      caps: { rna: 50, dna: 28 },
      effectDesc: 'RNA 上限 +50 · DNA 上限 +28',
      unlockCond: { type: 'always' }
    },
    {
      id: 'organelle', eraTier: 1, realm: 'cell',
      name: '细胞器', tag: '产出',
      desc: '在海水里自动吸收养分，持续催化产出 RNA。',
      baseCost: { rna: 22, dna: 5 }, scale: 1.27,
      rates: { rna: 1.25 },
      effectDesc: 'RNA +1.25/秒',
      unlockCond: { type: 'struct_or_node', structId: 'membrane', count: 1, nodeId: 'lipid_vesicle' }
    },
    {
      id: 'ribosome', eraTier: 1, realm: 'cell',
      name: '核糖体', tag: '蛋白',
      desc: '组装蛋白质的小车间，每级还提供 1 个自由基因点。',
      baseCost: { rna: 54, dna: 16 }, scale: 1.28,
      rates: { protein: 0.85 }, caps: { protein: 34 }, genePts: 1,
      effectDesc: '蛋白质 +0.85/秒 · 蛋白上限 +34 · 基因点 +1',
      unlockCond: { type: 'nodes', nodes: ['rna_translation'] }
    },
    {
      id: 'nucleus', eraTier: 1, realm: 'cell',
      name: '细胞核', tag: '基因',
      desc: '专门保存并稳定复制 DNA，每级提供 1 个自由基因点。',
      baseCost: { rna: 78, dna: 25, protein: 20 }, scale: 1.29,
      rates: { dna: 1.05 }, caps: { dna: 42 }, genePts: 1,
      effectDesc: 'DNA +1.05/秒 · DNA 上限 +42 · 基因点 +1',
      unlockCond: { type: 'nodes', nodes: ['nucleic_replication', 'rna_translation'] }
    },
    {
      id: 'lysosome', eraTier: 1, realm: 'cell',
      name: '溶酶体', tag: '杀毒',
      desc: '自动消灭来偷资源的噬菌体病毒，拆解成额外 RNA 与 DNA。',
      baseCost: { dna: 46, protein: 36 }, scale: 1.32,
      defenseLv: 1, lootPct: 0.12,
      effectDesc: '自动防卫 +1 · 驱逐掉落 +12%/级',
      unlockCond: { type: 'nodes', nodes: ['innate_immunity'] }
    },
    {
      id: 'flagellum', eraTier: 1, realm: 'cell',
      name: '鞭毛', tag: '游动',
      desc: '长出尾巴主动寻食，加快全体产出与手动采集。',
      baseCost: { dna: 56, protein: 44 }, scale: 1.32,
      globalPct: 0.04, clickPct: 0.14,
      effectDesc: '总产出 +4% · 点击采集 +14%',
      unlockCond: { type: 'nodes', nodes: ['motility'] }
    },
    {
      id: 'mitochondria', eraTier: 1, realm: 'cell',
      name: '线粒体', tag: '供能',
      desc: '细胞的能量工厂，借氧气高效产出 ATP 生物能。',
      baseCost: { dna: 80, protein: 66 }, scale: 1.30,
      rates: { atp: 1.55 }, caps: { atp: 58 },
      effectDesc: 'ATP +1.55/秒 · ATP 上限 +58',
      unlockCond: { type: 'nodes', nodes: ['aerobic_respiration'] }
    },

    // ---------- Tier 2 · 多细胞动物早期躯体（6 座） ----------
    {
      id: 'ani_body', eraTier: 2, realm: 'animal_early',
      name: '体壁与肌纤维', tag: '体型',
      desc: '细胞排成结实的体壁与肌纤维，开始长出真正的动物躯体。',
      baseCost: { dna: 120, protein: 95, atp: 65 }, scale: 1.28,
      rates: { biomass: 1.05 }, caps: { protein: 55, biomass: 60 },
      effectDesc: '生物质 +1.05/秒 · 蛋白/生物质上限 +55/+60',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_gut', eraTier: 2, realm: 'animal_early',
      name: '消化腔', tag: '消化',
      desc: '体内围出专门消化食物的空腔，吸收养分远超单细胞。',
      baseCost: { dna: 125, protein: 100 }, scale: 1.28,
      rates: { rna: 1.8, protein: 1.15 }, caps: { rna: 70 },
      effectDesc: 'RNA +1.8/秒 · 蛋白 +1.15/秒 · RNA 上限 +70',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_gill', eraTier: 2, realm: 'animal_early',
      name: '鳃与循环', tag: '供能',
      desc: '体表长出换气鳃丝与体液循环，把海水氧气送进每层组织。',
      baseCost: { dna: 135, protein: 105, biomass: 45 }, scale: 1.29,
      rates: { atp: 1.65 }, caps: { atp: 75 },
      effectDesc: 'ATP +1.65/秒 · ATP 上限 +75',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_fin', eraTier: 2, realm: 'animal_early',
      name: '鳍足与运动', tag: '游动',
      desc: '长出划水的鳍叶与附肢主动追食，全面取代单细胞鞭毛。',
      baseCost: { dna: 150, protein: 120, atp: 90 }, scale: 1.31,
      globalPct: 0.04, clickPct: 0.15,
      effectDesc: '总产出 +4% · 点击采集 +15%',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_defense', eraTier: 2, realm: 'animal_early',
      name: '棘刺与自卫器官', tag: '捕猎防卫',
      desc: '体表长出护体棘刺与毒囊，自动反击海生天敌并提升战利品。',
      baseCost: { protein: 135, atp: 105, biomass: 55 }, scale: 1.32,
      defenseLv: 1, lootPct: 0.12,
      effectDesc: '自动防卫 +1 · 驱逐掉落 +12%/级',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_ganglion', eraTier: 2, realm: 'animal_early',
      name: '原始神经节', tag: '神经',
      desc: '神经细胞聚成团块感知水流与猎物动向，统筹躯体发育。',
      baseCost: { dna: 140, atp: 130, biomass: 90 }, scale: 1.33,
      rates: { dna: 1.15 }, caps: { dna: 65 }, genePts: 1, globalPct: 0.05,
      effectDesc: 'DNA +1.15/秒 · DNA 上限 +65 · 基因点 +1 · 总产出 +5%',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },

    // ---------- Tier 2 · 多细胞藻植早期构造（5 座） ----------
    {
      id: 'plt_wall', eraTier: 2, realm: 'plant_early',
      name: '纤维素细胞壁', tag: '上限',
      desc: '给植物细胞套上坚韧纤维素外墙，稳步扩充全资源储量。',
      baseCost: { dna: 115, protein: 95, atp: 65 }, scale: 1.29,
      capAllPct: 0.04, caps: { biomass: 55 },
      effectDesc: '全上限 +4% · 生物质上限 +55',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_plastid', eraTier: 2, realm: 'plant_early',
      name: '密布叶绿体层', tag: '光合',
      desc: '把叶片面向阳光摊开，源源不断把阳光化成能量与遗传原料。',
      baseCost: { dna: 125, protein: 100 }, scale: 1.28,
      rates: { rna: 1.9, atp: 1.6 }, caps: { atp: 60 },
      effectDesc: 'RNA +1.9/秒 · ATP +1.6/秒 · ATP 上限 +60',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_holdfast', eraTier: 2, realm: 'plant_early',
      name: '固着器与根须', tag: '扎根',
      desc: '紧紧抓住岩石与湿泥吸收矿质，提高蛋白合成与手动采集。',
      baseCost: { dna: 135, atp: 95 }, scale: 1.29,
      rates: { protein: 1.15 }, clickPct: 0.15, caps: { protein: 55 },
      effectDesc: '蛋白 +1.15/秒 · 点击 +15% · 蛋白上限 +55',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_toxin', eraTier: 2, realm: 'plant_early',
      name: '苦碱与棘刺', tag: '防啃抗虫',
      desc: '叶片存满苦味物质与细刺，自动赶走啃食海胆与害虫。',
      baseCost: { protein: 135, atp: 105, biomass: 50 }, scale: 1.32,
      defenseLv: 1, lootPct: 0.12,
      effectDesc: '自动防啃 +1 · 吸收奖励 +12%/级',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_meristem', eraTier: 2, realm: 'plant_early',
      name: '分生组织', tag: '生长',
      desc: '茎尖与叶基不断分裂出新细胞，持续长出嫩枝与稳定基因。',
      baseCost: { dna: 140, protein: 115, atp: 100 }, scale: 1.31,
      rates: { biomass: 1.05, dna: 1.1 }, caps: { dna: 65 }, genePts: 1,
      effectDesc: '生物质 +1.05 · DNA +1.1/秒 · DNA 上限 +65 · 基因点 +1',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },

    // ---------- Tier 2 · 真菌菌丝网络构造（5 座） ----------
    {
      id: 'fng_chitin', eraTier: 2, realm: 'fungi_early',
      name: '几丁质菌壁', tag: '护壁',
      desc: '厚实耐酸的几丁质外壳，扩大全资源容量并抵御外来菌群窃取。',
      baseCost: { dna: 115, protein: 95, atp: 65 }, scale: 1.29,
      capAllPct: 0.04, caps: { biomass: 50, protein: 45 }, drainMult: 0.85,
      effectDesc: '全上限 +4% · 生物质/蛋白上限 +50/+45 · 袭扰 -15%',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_enzyme', eraTier: 2, realm: 'fungi_early',
      name: '胞外分解酶', tag: '分解',
      desc: '向泥土与倒木分泌强力消化酶，分解残骸收获大增。',
      baseCost: { dna: 125, protein: 100 }, scale: 1.28,
      rates: { rna: 1.9, protein: 1.2 }, lootPct: 0.14,
      effectDesc: 'RNA +1.9/秒 · 蛋白 +1.2/秒 · 分解掉落 +14%/级',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_hypha', eraTier: 2, realm: 'fungi_early',
      name: '蔓延菌丝束', tag: '蔓延',
      desc: '成束菌丝向四面八方钻进湿土，加快全部产出与手动分解。',
      baseCost: { dna: 135, protein: 110, atp: 85 }, scale: 1.31,
      rates: { biomass: 1.05 }, globalPct: 0.04, clickPct: 0.15,
      effectDesc: '生物质 +1.05/秒 · 总产出 +4% · 点击 +15%',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_antibio', eraTier: 2, realm: 'fungi_early',
      name: '抗菌素腺', tag: '抗菌防卫',
      desc: '自动分泌抗菌素驱逐竞争霉菌与食菌虫，回收额外养分。',
      baseCost: { protein: 135, atp: 105, biomass: 55 }, scale: 1.32,
      defenseLv: 1, lootPct: 0.12,
      effectDesc: '自动抗菌 +1 · 奖励 +12%/级',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_spore', eraTier: 2, realm: 'fungi_early',
      name: '孢子基因库', tag: '孢子',
      desc: '把适应环境的基因打包成无数孢子，提供基因点与充沛能量。',
      baseCost: { dna: 140, protein: 115, biomass: 70 }, scale: 1.32,
      rates: { dna: 1.15, atp: 1.55 }, caps: { dna: 65, atp: 65 }, genePts: 1,
      effectDesc: 'DNA +1.15 · ATP +1.55/秒 · DNA/ATP 上限 +65 · 基因点 +1',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },

    // ---------- Tier 3 · 陆地动物进阶躯体（5 座） ----------
    {
      id: 'land_skeleton', eraTier: 3, realm: 'animal_land',
      name: '骨骼 / 几丁质外甲', tag: '体格',
      desc: '撑起摆脱浮力后的沉重躯体，让陆地生命长得更大更结实。',
      baseCost: { protein: 195, atp: 155, biomass: 110 }, scale: 1.32,
      rates: { biomass: 1.25 }, caps: { protein: 105, biomass: 110 },
      effectDesc: '生物质 +1.25/秒 · 蛋白/生物质上限 +105/+110',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_lung', eraTier: 3, realm: 'animal_land',
      name: '肺与气管系统', tag: '呼吸',
      desc: '直接呼吸富含氧气的陆地空气，爆发远超水中的高能代谢。',
      baseCost: { dna: 185, protein: 210, biomass: 150 }, scale: 1.32,
      rates: { atp: 1.75 }, caps: { atp: 120 },
      effectDesc: 'ATP +1.75/秒 · ATP 上限 +120',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_limb', eraTier: 3, realm: 'animal_land',
      name: '强健四肢 / 翅翼', tag: '行动',
      desc: '奔跑、攀爬或振翅翱翔，大范围觅食提升全部产出。',
      baseCost: { dna: 260, atp: 280, biomass: 230 }, scale: 1.34,
      globalPct: 0.04, clickPct: 0.18, rates: { rna: 2.0 },
      effectDesc: '总产出 +4% · 点击 +18% · RNA +2.0/秒',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_hunt', eraTier: 3, realm: 'animal_land',
      name: '利爪与感官捕猎', tag: '捕猎防卫',
      desc: '敏锐嗅觉视力配合尖牙利爪，自动协助狩猎并威慑陆地天敌。',
      baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
      defenseLv: 1, lootPct: 0.15, rates: { protein: 1.35 },
      effectDesc: '自动捕猎 +1 · 掉落 +15% · 蛋白 +1.35/秒',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_cortex', eraTier: 3, realm: 'animal_land',
      name: '大脑皮层与协作', tag: '智慧',
      desc: '发达的大脑皮层带来记忆、学习与群体配合，直指智慧觉醒。',
      baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
      rates: { dna: 1.35 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.05,
      effectDesc: 'DNA +1.35/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +5%',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },

    // ---------- Tier 3 · 海洋动物进阶躯体（4 座） ----------
    {
      id: 'sea_heart', eraTier: 3, realm: 'animal_sea',
      name: '高压循环系统', tag: '供能',
      desc: '强力心脏与闭管循环，在深水高压下依然保持澎湃动力。',
      baseCost: { dna: 185, protein: 210, biomass: 140 }, scale: 1.32,
      rates: { atp: 1.85 }, caps: { atp: 120, rna: 110 },
      effectDesc: 'ATP +1.85/秒 · ATP/RNA 上限 +120/+110',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_mantle', eraTier: 3, realm: 'animal_sea',
      name: '喷水推进 / 尾鳍', tag: '游速',
      desc: '像箭一样在礁海与远洋穿梭，提升觅食速度与总产出。',
      baseCost: { dna: 260, atp: 280, biomass: 230 }, scale: 1.34,
      globalPct: 0.04, clickPct: 0.18, rates: { rna: 2.0 },
      effectDesc: '总产出 +4% · 点击 +18% · RNA +2.0/秒',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_tentacle', eraTier: 3, realm: 'animal_sea',
      name: '灵巧腕足 / 螯钳', tag: '捕猎',
      desc: '既能精准撬开贝壳与捕鱼，又能搬石头修筑海底石穴。',
      baseCost: { protein: 185, atp: 150 }, scale: 1.32,
      rates: { protein: 1.3, biomass: 1.2 }, caps: { protein: 105, biomass: 110 }, lootPct: 0.15,
      effectDesc: '蛋白 +1.3 · 生物质 +1.2/秒 · 上限 +105/+110 · 掉落 +15%',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_sonar', eraTier: 3, realm: 'animal_sea',
      name: '变色发光 / 感知网', tag: '智识防卫',
      desc: '靠发光、声呐与皮肤变色交流预警，自动反击并催生海洋智慧。',
      baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
      rates: { dna: 1.3 }, caps: { dna: 125 }, genePts: 2, defenseLv: 1, globalPct: 0.05,
      effectDesc: 'DNA +1.3/秒 · DNA 上限 +125 · 基因点 +2 · 防卫 +1 · 总产出 +5%',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },

    // ---------- Tier 3 · 进阶植物构造（4 座） ----------
    {
      id: 'plt_vascular', eraTier: 3, realm: 'plant_adv',
      name: '维管输导束', tag: '输导',
      desc: '纵贯根茎叶的高速输水与养分管道，撑起庞大的植物躯体。',
      baseCost: { dna: 180, protein: 185, atp: 145 }, scale: 1.32,
      rates: { atp: 2.1, protein: 1.6 }, capAllPct: 0.04, caps: { atp: 90, protein: 90 },
      effectDesc: 'ATP +2.1 · 蛋白 +1.6/秒 · 全上限 +4% · ATP/蛋白上限 +90',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_canopy', eraTier: 3, realm: 'plant_adv',
      name: '冠层枝叶', tag: '光合',
      desc: '高高舒展的枝叶冠层抢占整片阳光，持续堆积茂密枝叶。',
      baseCost: { dna: 215, atp: 225, biomass: 140 }, scale: 1.33,
      rates: { rna: 2.3, biomass: 1.65 }, caps: { biomass: 110 }, clickPct: 0.18,
      effectDesc: 'RNA +2.3 · 生物质 +1.65/秒 · 生物质上限 +110 · 点击 +18%',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_defense', eraTier: 3, realm: 'plant_adv',
      name: '树皮硬甲 / 防虫毒腺', tag: '防啃抗虫',
      desc: '厚实木质树皮配防虫树脂，自动驱赶啃叶虫群并吸收肥力。',
      baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
      defenseLv: 1, lootPct: 0.15,
      effectDesc: '自动防啃/捕虫 +1 · 奖励 +15%/级',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_network', eraTier: 3, realm: 'plant_adv',
      name: '根际共生与电信号网', tag: '感知',
      desc: '根系在地底彼此相连，以化学与动作电位传讯，孕育植物智慧。',
      baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
      rates: { dna: 1.65 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.06,
      effectDesc: 'DNA +1.65/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +6%',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },

    // ---------- Tier 3 · 进阶真菌构造（4 座） ----------
    {
      id: 'fng_digester', eraTier: 3, realm: 'fungi_adv',
      name: '强效木质素分解', tag: '分解',
      desc: '分泌罕见的木质素分解酶，连最硬的古树倒木也能彻底化成养分。',
      baseCost: { dna: 180, protein: 185 }, scale: 1.32,
      rates: { rna: 2.0, protein: 1.4, atp: 1.7 }, caps: { atp: 115 }, lootPct: 0.18,
      effectDesc: 'RNA +2.0 · 蛋白 +1.4 · ATP +1.7/秒 · ATP 上限 +115 · 分解 +18%',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_fruiting', eraTier: 3, realm: 'fungi_adv',
      name: '子实体群', tag: '体型',
      desc: '雨后成片涌出的巨型菌盖与子实体群，快速扩充菌体储量。',
      baseCost: { dna: 185, protein: 195, atp: 160 }, scale: 1.33,
      rates: { biomass: 1.45 }, caps: { biomass: 110, protein: 105 },
      effectDesc: '生物质 +1.45/秒 · 生物质/蛋白上限 +110/+105',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_shield', eraTier: 3, realm: 'fungi_adv',
      name: '化学护域', tag: '抗菌防卫',
      desc: '在整片领地布下精准抗菌化学屏障，自动压制竞争霉菌与食菌虫。',
      baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
      defenseLv: 1, lootPct: 0.15,
      effectDesc: '自动抗菌驱虫 +1 · 奖励 +15%/级',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_woodwide', eraTier: 3, realm: 'fungi_adv',
      name: '地下通信菌网', tag: '菌网',
      desc: '连接整座森林的地下菌丝互联网，靠脉冲传递养分与林地信息。',
      baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
      rates: { dna: 1.55 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.06,
      effectDesc: 'DNA +1.55/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +6%',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    }
  ];

  // =========================================================================
  // 3. 13 组互斥物种进化分叉组（严格不含细胞期早期分叉！从生物界大分化起步）
  // =========================================================================
  const EVO_GROUPS = {
    kingdom:        { id: 'kingdom',        title: '生命大分岔 · 走哪条生命之路', big: true },
    body_plan:      { id: 'body_plan',      kingdom: 'animal', title: '动物分岔 · 身体蓝图', big: true },
    ceph_life:      { id: 'ceph_life',      kingdom: 'animal', title: '头足类 · 独居还是群居', final: true },
    arthro_way:     { id: 'arthro_way',     kingdom: 'animal', title: '节肢动物 · 留海还是登陆' },
    arthro_land:    { id: 'arthro_land',    kingdom: 'animal', title: '登陆节肢 · 六条腿还是八条腿' },
    insect_life:    { id: 'insect_life',    kingdom: 'animal', title: '昆虫 · 怎么过日子', final: true },
    tetrapod_egg:   { id: 'tetrapod_egg',   kingdom: 'animal', title: '四足动物 · 怎么生孩子' },
    amniote_line:   { id: 'amniote_line',   kingdom: 'animal', title: '羊膜动物 · 走哪一支' },
    mammal_order:   { id: 'mammal_order',   kingdom: 'animal', title: '哺乳动物 · 去哪里讨生活' },
    primate_line:   { id: 'primate_line',   kingdom: 'animal', title: '灵长类 · 最后一步', final: true },
    carnivora_line: { id: 'carnivora_line', kingdom: 'animal', title: '食肉类 · 最后一步', final: true },
    sauro_line:     { id: 'sauro_line',     kingdom: 'animal', title: '蜥形类 · 走哪一支' },
    reptile_line:   { id: 'reptile_line',   kingdom: 'animal', title: '爬行类 · 最后一步', final: true },
    plant_way:      { id: 'plant_way',      kingdom: 'plant',  title: '植物分岔 · 留海还是登陆', big: true },
    plant_form:     { id: 'plant_form',     kingdom: 'plant',  title: '维管植物 · 长成什么样' },
    fungi_way:      { id: 'fungi_way',      kingdom: 'fungi',  title: '真菌分岔 · 找谁过日子', big: true },
    fungi_form:     { id: 'fungi_form',     kingdom: 'fungi',  title: '真菌 · 地下还是地上' }
  };

  // =========================================================================
  // 4. 97 个数据驱动古生物进化节点（完整覆盖 40 亿年前冥古宙 → 新生代 23 个终点物种）
  //    所有节点 effects 仅作用于 Era 0 自身，进入 Era 1 绝不携带跨时代额外加成！
  // =========================================================================
  const EVO_NODES = [
    // ---------- 细胞时代（全物种 100% 统一线性/汇聚历程，0 早熟分叉！） ----------
    {
      id: 'lipid_vesicle', kind: 'tech', route: 'cell', tier: 1,
      name: '形成细胞', prereqs: [], cost: { rna: 22 },
      desc: '磷脂分子围合出完整细胞外壳：解锁「细胞器」，手动合成 RNA 基础值翻倍。',
      effects: { click_rna_base: 2 },
      stage: 'protocell', stageLabel: '原初细胞', scene: 'map_ep1_hadean', ageMa: 3900
    },
    {
      id: 'rna_translation', kind: 'tech', route: 'cell', tier: 2,
      name: '合成蛋白质', prereqs: ['lipid_vesicle'], cost: { rna: 70, dna: 18 },
      desc: '密码子翻译机制成形：解锁「蛋白质」、手动催化蛋白、「核糖体」与自由基因通道！',
      unlockRes: ['protein'],
      stage: 'prokaryote', stageLabel: '原核细胞', scene: 'map_ep2_archean', ageMa: 3700
    },
    {
      id: 'nucleic_replication', kind: 'tech', route: 'cell', tier: 2,
      name: 'DNA 复制', prereqs: ['lipid_vesicle'], cost: { rna: 88, dna: 26 },
      desc: '双螺旋复制酶稳定运转：手动固化 DNA 耗 RNA 降至 1.2、产出 +50%，解锁「细胞核」。',
      effects: { dna_click_cost: 0.6, dna_click_gain: 1.5 },
      stage: 'prokaryote', stageLabel: '稳定基因', scene: 'map_ep2_archean', ageMa: 3700
    },
    {
      id: 'innate_immunity', kind: 'tech', route: 'cell', tier: 3,
      name: '免疫防御', prereqs: ['rna_translation'], cost: { rna: 135, dna: 45, protein: 32 },
      desc: '细胞学会识别入侵噬菌体：解锁「溶酶体」自动清毒并回收核酸。',
      ageMa: 3400
    },
    {
      id: 'motility', kind: 'tech', route: 'cell', tier: 3,
      name: '摆尾游动', prereqs: ['rna_translation', 'nucleic_replication'], cost: { rna: 145, dna: 52, protein: 30 },
      desc: '分子马达驱动原生质游动寻食：解锁「鞭毛」。',
      ageMa: 3300
    },
    {
      id: 'eukaryote', kind: 'tech', route: 'cell', tier: 4,
      name: '真核细胞', prereqs: ['innate_immunity', 'motility'], cost: { rna: 230, dna: 95, protein: 68 },
      desc: '细胞内部形成膜系区室：全资源上限 +30%，开启「生命大分岔（动物 / 植物 / 真菌）」！（会引发大氧化氧气危机）',
      effects: { cap_all: 1.3 },
      stage: 'eukaryote', stageLabel: '真核细胞', scene: 'map_ep3_proterozoic', ageMa: 2450,
      crisis: 'oxidation'
    },
    {
      id: 'aerobic_respiration', kind: 'tech', route: 'cell', tier: 5,
      name: '有氧呼吸', prereqs: ['eukaryote'], cost: { dna: 145, protein: 105 },
      desc: '把有毒游离氧转化为澎湃能量：解锁「ATP」与「线粒体」，具备化解氧气危机的能力！',
      unlockRes: ['atp'],
      stageLabel: '有氧呼吸', ageMa: 2300
    },

    // ---------- 生命大分岔（真核之后首个真正的进化树分叉） ----------
    {
      id: 'kingdom_animal', kind: 'fork', group: 'kingdom', route: 'animal', tier: 5, setsKingdom: 'animal',
      name: '动物 · 吞噬作用', prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
      desc: '把其它细胞整个吞进体内消化。从此走上主动运动、感官与捕食之路。',
      effects: { click: 1.2, loot: 1.2, rate_rna: 0.94 },
      pro: '主动捕食：点击与掉落 +20%', con: '需不断觅食：RNA -6%', ageMa: 1800
    },
    {
      id: 'kingdom_plant', kind: 'fork', group: 'kingdom', route: 'plant', tier: 5, setsKingdom: 'plant',
      name: '植物 · 叶绿体', prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
      desc: '将光合蓝藻收编为叶绿体，晒太阳便有源源不断的能量，代价是固着不动。',
      effects: { rate_atp: 1.14, rate_rna: 1.08, click: 0.85 },
      pro: '光合自养：ATP +14%、RNA +8%', con: '固着生长：点击 -15%', ageMa: 1800
    },
    {
      id: 'kingdom_fungi', kind: 'fork', group: 'kingdom', route: 'fungi', tier: 5, setsKingdom: 'fungi',
      name: '真菌 · 几丁质', prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
      desc: '筑起几丁质细胞壁，胞外酶分解万物，未来用菌丝连成广袤地下网络。',
      effects: { cap_all: 1.1, loot: 1.25, rate_atp: 0.92 },
      pro: '分解万物：全上限 +10%、掉落 +25%', con: '无法光合：ATP -8%', ageMa: 1800
    },

    // ==================== 动物路线（16 物种） ====================
    {
      id: 'multicellular', kind: 'tech', route: 'animal', kingdom: 'animal', tier: 6,
      name: '多细胞动物', prereqs: ['aerobic_respiration', 'kingdom_animal'], cost: { dna: 185, protein: 135, atp: 85 },
      desc: '告别单细胞！解锁「生物质」与 Tier 2 多细胞早期躯体构造，迎战全球冰封并步入寒武纪蓝图大爆发。',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '多细胞动物', scene: 'map_ep4_cambrian', ageMa: 750,
      crisis: 'snowball'
    },
    // 寒武纪身体蓝图 3 选 1
    {
      id: 'bp_mollusc', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '软体动物', desc: '身躯柔软、背覆护壳在海底爬行。后续通向头足类：章鱼族 / 乌贼族。',
      effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '有壳护身', con: '行动偏慢',
      stage: 'mollusc', stageLabel: '软体动物', scene: 'map_ep4_cambrian', ageMa: 530
    },
    {
      id: 'bp_arthropod', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '节肢动物', desc: '体表分化出分节硬甲与多对附肢。后续通向甲壳蟹族、昆虫或蛛形类。',
      effects: { rate_protein: 1.14, scale: 0.97, rate_rna: 0.94 }, pro: '硬甲分节', con: '甲壳费料',
      stage: 'arthropod', stageLabel: '节肢动物', scene: 'map_ep4_cambrian', ageMa: 530
    },
    {
      id: 'bp_chordate', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '脊索动物', desc: '背部演化出柔韧脊索，游得又快又稳。后续通向鱼类、两栖、恐龙、鸟与哺乳类。',
      effects: { rate_biomass: 1.16, cap_all: 0.96 }, pro: '流线高速', con: '缺乏护甲',
      stage: 'chordate', stageLabel: '脊索动物', scene: 'map_ep4_cambrian', ageMa: 530
    },

    // ---- 软体 → 头足类 → 章鱼族 / 乌贼族 ----
    {
      id: 'mol_shell', prereqs: ['bp_mollusc'], mix: 'pa',
      name: '浮力外壳', desc: '壳内隔出气室，像潜水艇一般自由上浮下沉。',
      effects: { rate_atp: 1.12 }, stage: 'nautiloid', stageLabel: '鹦鹉螺', scene: 'map_ord_cephalopod_reef', ageMa: 485
    },
    {
      id: 'mol_cephalopod', prereqs: ['mol_shell'], mix: 'pab',
      name: '头足类 · 甩掉外壳', desc: '卸下沉重外壳改靠喷水高速推进，腕足愈发灵巧（步入 Tier 3 海洋进阶躯体，触发奥陶纪冰期）。',
      effects: { click: 1.2, rate_biomass: 1.1 }, stage: 'cephalopod', stageLabel: '头足类', ageMa: 445, crisis: 'ord_ice'
    },
    {
      id: 'mol_brain', prereqs: ['mol_cephalopod'], mix: 'dab',
      name: '大脑与腕足', desc: '主脑扩张，每条腕足都长出独立神经节协同干活。',
      effects: { rate_dna: 1.14 }, stage: 'cephalopod_brain', stageLabel: '分布式腕足脑', ageMa: 410
    },
    {
      id: 'mol_skin', prereqs: ['mol_brain'], mix: 'dpb',
      name: '变色皮肤', desc: '皮肤遍布色素小囊瞬息拟态伪装（触发泥盆纪海洋缺氧危机）。',
      effects: { loot: 1.18, drain: 0.75 }, stage: 'cephalopod_skin', stageLabel: '变色伪装', scene: 'map_ocean_den', ageMa: 372, crisis: 'anoxia'
    },
    {
      id: 'leaf_octigoran', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'octigoran',
      name: '独居 · 八腕巧手（章鱼族）', desc: '栖居深海石洞，八条腕足精密操控工具与热泉压差。',
      effects: { click: 1.15, loot: 0.9 }, pro: '八腕巧手', con: '独居少群', habitat: 'water', ageMa: 300
    },
    {
      id: 'leaf_teuthid', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'teuthid',
      name: '群居 · 发光交流（乌贼族）', desc: '成群巡游礁海，以瞬息闪烁的体表生物荧光编织语言。',
      effects: { global: 1.05, rate_rna: 1.1, click: 0.9 }, pro: '发光交流', con: '身躯偏软', habitat: 'water', ageMa: 300
    },

    // ---- 节肢 → 留海甲壳(蟹族) | 登陆气管(昆虫[蚁/螳螂] / 蛛形[蛛族]) ----
    {
      id: 'arth_sea', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pa',
      name: '留在海里 · 甲壳类', desc: '留在海洋演化厚重甲壳（步入 Tier 3 海洋进阶躯体），通向蟹族。',
      effects: { cap_all: 1.1, drain: 0.7, click: 0.9 }, pro: '甲厚安全', con: '略显笨重',
      stage: 'crustacean', stageLabel: '甲壳类', habitat: 'water', scene: 'map_ord_cephalopod_reef', ageMa: 485
    },
    {
      id: 'arth_land', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pab',
      name: '登陆 · 气管呼吸', desc: '演化出细密气管直吸空气爬上潮汐滩涂（步入 Tier 3 陆地进阶躯体），通向昆虫或蛛形类。',
      effects: { rate_biomass: 1.14, rate_atp: 1.08, cap_all: 0.94 }, pro: '率先登岸', con: '初期怕干',
      stage: 'arthropod_land', stageLabel: '节肢登陆', habitat: 'land', scene: 'map_sil_tidal', ageMa: 430
    },
    {
      id: 'crust_armor', prereqs: ['arth_sea'], mix: 'pb',
      name: '钙化硬壳', desc: '从海水中沉积碳酸钙，甲壳坚硬如岩（触发奥陶纪末冰期）。',
      effects: { rate_protein: 1.12 }, stage: 'crustacean_armor', stageLabel: '钙化硬壳', ageMa: 445, crisis: 'ord_ice'
    },
    {
      id: 'crust_tide', prereqs: ['crust_armor'], mix: 'dpb',
      name: '潮汐筑巢', desc: '在潮间礁石间堆筑石巢，随潮汐进退（触发泥盆纪海洋缺氧危机）。',
      effects: { rate_dna: 1.12, cap_all: 1.06 }, stage: 'crustacean_den', stageLabel: '潮汐筑巢', scene: 'map_sil_tidal', ageMa: 372, crisis: 'anoxia'
    },
    {
      id: 'leaf_carcinid', prereqs: ['crust_tide'], mix: 'dpab', isLeaf: true, species: 'carcinid',
      name: '蟹族 · 大钳与石巢', desc: '双螯既能精准加工也能强悍防卫，建起坚固的海底石巢聚落。',
      effects: { cap_all: 1.06, loot: 1.12 }, habitat: 'water', scene: 'map_ocean_den', ageMa: 300
    },
    {
      id: 'arth_insect', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
      name: '六条腿 · 昆虫', desc: '身躯分为头胸腹三段，六足疾行且繁衍极快。',
      effects: { rate_biomass: 1.12, scale: 0.97, cap_all: 0.94 }, pro: '繁衍迅捷', con: '个体偏小',
      stage: 'insect', stageLabel: '昆虫', ageMa: 400
    },
    {
      id: 'arth_arachnid', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
      name: '八条腿 · 蛛形类', desc: '八条长足配毒螯潜伏暗处设伏捕猎。',
      effects: { loot: 1.25, click: 1.12, rate_biomass: 0.92 }, pro: '伏击大师', con: '繁衍偏慢',
      stage: 'arachnid', stageLabel: '蛛形类', ageMa: 400
    },
    {
      id: 'insect_wings', prereqs: ['arth_insect'], mix: 'pa',
      name: '长出翅膀', desc: '背部演化出两对薄翅，成为地球第一批翱翔天空的生命。',
      effects: { rate_atp: 1.14, click: 1.12 }, stage: 'insect_wing', stageLabel: '有翅昆虫', scene: 'map_carb_swamp', ageMa: 320
    },
    {
      id: 'insect_meta', prereqs: ['insect_wings'], mix: 'dab',
      name: '完全变态', desc: '幼虫与成虫彻底错开生态位不再争食（触发二叠纪末大灭绝）。',
      effects: { rate_biomass: 1.14 }, stage: 'insect_meta', stageLabel: '完全变态', scene: 'map_perm_basin', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'leaf_antid', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'antid',
      name: '群居 · 分工蚁巢（蚁族）', desc: '千万个体靠信息素高度分工筑巢，秩序井然。',
      effects: { global: 1.06, scale: 0.96, click: 0.9 }, pro: '分工协作', con: '单体较弱', scene: 'map_meso_forest', ageMa: 120
    },
    {
      id: 'leaf_mantis', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'mantis',
      name: '独居 · 镰刀猎手（螳螂族）', desc: '前肢特化为迅捷镰刀，精准伏击一击必中。',
      effects: { click: 1.2, loot: 1.18, global: 0.96 }, pro: '快刀伏击', con: '独来独往', scene: 'map_meso_forest', ageMa: 120
    },
    {
      id: 'spider_silk', prereqs: ['arth_arachnid'], mix: 'pa',
      name: '吐丝', desc: '腹部纺器吐出高强度蛋白丝，用于护卵、垂降与筑巢。',
      effects: { cap_all: 1.08 }, stage: 'arachnid_silk', stageLabel: '吐丝', scene: 'map_carb_swamp', ageMa: 380
    },
    {
      id: 'spider_web', prereqs: ['spider_silk'], mix: 'dab',
      name: '织网', desc: '以蛋白丝编织精密力学陷阱网拦截飞虫（触发二叠纪末大灭绝）。',
      effects: { loot: 1.18, rate_dna: 1.1 }, stage: 'arachnid_web', stageLabel: '织网', scene: 'map_perm_basin', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'leaf_arachnid', prereqs: ['spider_web'], mix: 'dpab', isLeaf: true, species: 'arachnid',
      name: '蛛族 · 丝线巧手', desc: '以丝编绳、织网、搭桥，结构工程与耐性俱是一流。',
      effects: { loot: 1.12, click: 1.1 }, scene: 'map_meso_forest', ageMa: 180
    },

    // ---- 脊索 → 有颌鱼 → 肉鳍鱼 → 提塔利克登陆 → 两栖(绿螈) | 羊膜卵(合弓→哺乳 / 蜥形→爬行/恐龙→鸟/翼龙) ----
    {
      id: 'jawed_fish', prereqs: ['bp_chordate'], mix: 'dp',
      name: '有颌鱼 · 长出下巴', desc: '鳃弓演化出强力开合颌骨称霸古海（触发奥陶纪末冰期）。',
      effects: { click: 1.15, rate_protein: 1.1 }, stage: 'fish', stageLabel: '有颌鱼', scene: 'map_ord_cephalopod_reef', ageMa: 443, crisis: 'ord_ice'
    },
    {
      id: 'lobe_fin', prereqs: ['jawed_fish'], mix: 'pab',
      name: '肉鳍鱼 · 鳍里长骨头', desc: '胸腹鳍内长出承重骨骼，可在浅水滩底撑起身体爬行。',
      effects: { rate_biomass: 1.12, rate_dna: 1.1 }, stage: 'lobe_fish', stageLabel: '肉鳍鱼', scene: 'map_ep5_devonian', ageMa: 400
    },
    {
      id: 'tetrapod_land', prereqs: ['lobe_fin'], mix: 'dab',
      name: '登陆 · 提塔利克', desc: '长出颈部与四肢雏形，首次探出水面呼吸空气（步入 Tier 3 陆地进阶躯体，触发泥盆纪海洋缺氧）。',
      effects: { rate_atp: 1.08, cap_all: 1.06 }, stage: 'tetrapod', stageLabel: '四足鱼登陆', habitat: 'land', ageMa: 370, crisis: 'anoxia'
    },
    {
      id: 'tet_amphibian', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'pab',
      name: '水里产卵 · 两栖类', desc: '幼体栖水、成体登岸，湿润皮肤辅助呼吸，通向绿螈族。',
      effects: { rate_rna: 1.12, rate_biomass: 1.1, cap_all: 0.94 }, pro: '水陆双栖', con: '离不开水边',
      stage: 'amphibian', stageLabel: '两栖类', habitat: 'land', scene: 'map_carb_swamp', ageMa: 340
    },
    {
      id: 'tet_amniote', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'dab',
      name: '带壳的蛋 · 羊膜卵', desc: '羊膜与硬壳锁住胚胎水分，彻底告别水体迈向广袤内陆！',
      effects: { cap_all: 1.1, rate_atp: 1.06, rate_protein: 0.93 }, pro: '彻底征服陆地', con: '繁育耗料',
      stage: 'amniote', stageLabel: '羊膜动物', habitat: 'land', scene: 'map_carb_swamp', ageMa: 312
    },
    {
      id: 'amph_skin', prereqs: ['tet_amphibian'], mix: 'pa',
      name: '会呼吸的皮肤', desc: '半透湿皮直接进行气体交换，泥泽与溪流皆可久居。',
      effects: { rate_atp: 1.08 }, stage: 'amphibian_skin', stageLabel: '湿皮呼吸', ageMa: 300
    },
    {
      id: 'amph_algae', prereqs: ['amph_skin'], mix: 'dab',
      name: '皮里住进绿藻', desc: '让光合绿藻共生于半透皮肤中（触发二叠纪末大灭绝）。',
      effects: { rate_rna: 1.12, rate_biomass: 1.08 }, stage: 'amphibian_algae', stageLabel: '藻类共生', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'leaf_chlorosalamander', prereqs: ['amph_algae'], mix: 'dpab', isLeaf: true, species: 'chlorosalamander',
      name: '绿螈族 · 晒太阳回血', desc: '表皮绿藻供能省粮，断肢还能惊人再生。',
      effects: { rate_atp: 1.08, cap_all: 1.06 }, scene: 'map_meso_forest', ageMa: 150
    },
    {
      id: 'am_synapsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dab',
      name: '合弓类 · 似哺乳爬行动物', desc: '牙齿分化且体温趋于恒定，是全体哺乳动物的远祖。',
      effects: { rate_atp: 1.08, click: 1.08, rate_biomass: 0.93 }, pro: '代谢高能', con: '耗能偏大',
      stage: 'synapsid', stageLabel: '合弓类', scene: 'map_perm_basin', ageMa: 300
    },
    {
      id: 'am_sauropsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dpb',
      name: '蜥形类 · 鳞片护身', desc: '角质鳞甲极度耐旱，通向爬行类、恐龙→鸟类与翼龙。',
      effects: { cap_all: 1.08, drain: 0.75, rate_biomass: 1.08, rate_atp: 0.93 }, pro: '鳞甲耐旱', con: '初期畏寒',
      stage: 'sauropsid', stageLabel: '蜥形类', scene: 'map_perm_basin', ageMa: 300
    },
    {
      id: 'mammal', prereqs: ['am_synapsid'], mix: 'dpb',
      name: '哺乳动物 · 喂奶长毛', desc: '毛发保温配哺乳育幼，躲在洞穴熬过二叠纪末大灭绝！',
      effects: { global: 1.06, rate_dna: 1.1 }, stage: 'mammal', stageLabel: '哺乳动物', scene: 'map_meso_forest', ageMa: 250, crisis: 'permian'
    },
    {
      id: 'mam_primate', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '上树 · 灵长类', desc: '攀上树冠演化出抓握五指与双眼立体视觉（经历白垩纪末小行星撞击）。',
      effects: { rate_dna: 1.12, click: 1.08, rate_biomass: 0.93 }, pro: '手巧脑大', con: '成长偏慢',
      stage: 'primate', stageLabel: '灵长类', scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'mam_carnivora', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '打猎 · 食肉类', desc: '裂齿利爪配敏锐嗅觉，以主动围猎立足大地（经历白垩纪末小行星撞击）。',
      effects: { click: 1.18, loot: 1.18, rate_rna: 0.93 }, pro: '尖牙利爪', con: '代谢耗粮',
      stage: 'carnivore', stageLabel: '食肉类', scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'mam_cetacean', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '回到大海 · 鲸豚类', desc: '重返海洋前肢化鳍，切换至 Tier 3 海洋进阶躯体（经历白垩纪末小行星撞击）。',
      effects: { cap_all: 1.1, rate_rna: 1.08, rate_protein: 0.93 }, pro: '纵横深海', con: '告别陆地',
      stage: 'cetacean', stageLabel: '鲸豚类', habitat: 'water', scene: 'map_ceno_coast', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'leaf_homo_sapiens', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_sapiens',
      name: '走出草原 · 人类', desc: '直立双足解放灵巧双手，开启工具、语言与社会协作纪元。',
      effects: { global: 1.05, click: 0.92 }, pro: '泛用创造', con: '缺乏利爪', ageMa: 0.3
    },
    {
      id: 'leaf_homo_borealis', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_borealis',
      name: '留在冰原 · 冰原人', desc: '定居高纬冰缘，体格敦实厚重且极度耐寒。',
      effects: { cap_all: 1.08, snow_immune: true, rate_biomass: 0.93 }, pro: '极寒免疫', con: '热量消耗高', ageMa: 0.4
    },
    {
      id: 'leaf_lupine', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'lupine',
      name: '成群打猎 · 狼族', desc: '以家族集群嚎叫协同围猎，纪律与耐力惊人。',
      effects: { loot: 1.18, rate_rna: 0.95 }, pro: '群体围猎', con: '不善农耕', ageMa: 1.0
    },
    {
      id: 'leaf_felid', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'felid',
      name: '夜里伏击 · 猫族', desc: '夜视敏锐、身手矫健，擅长精准突袭与灵活技艺。',
      effects: { click: 1.2, cap_all: 0.96 }, pro: '夜视伏击', con: '不喜繁重苦役', ageMa: 1.0
    },
    {
      id: 'leaf_cetacean', prereqs: ['mam_cetacean'], mix: 'dpab', isLeaf: true, species: 'cetacean',
      name: '鲸豚族 · 远海歌者', desc: '巨大脑容与跨洋低频声呐合唱，构筑海洋声学文明。',
      effects: { rate_rna: 1.08, global: 1.04 }, habitat: 'water', scene: 'map_ceno_coast', ageMa: 5
    },
    {
      id: 'sau_reptile', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dpb',
      name: '贴地生活 · 爬行类', desc: '低耗能变温策略省吃俭用，熬过二叠纪末大灭绝。',
      effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '极度省粮', con: '行动迟缓',
      stage: 'reptile', stageLabel: '爬行类', ageMa: 250, crisis: 'permian'
    },
    {
      id: 'sau_dinosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dab',
      name: '站起来跑 · 恐龙', desc: '直立四肢步态高速奔跑，称霸中生代大地（经历二叠纪末大灭绝）。',
      effects: { global: 1.07, rate_biomass: 1.1, rate_atp: 0.93 }, pro: '中生代霸主', con: '体型耗能大',
      stage: 'dinosaur', stageLabel: '恐龙', scene: 'map_meso_forest', ageMa: 240, crisis: 'permian'
    },
    {
      id: 'sau_pterosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'pab',
      name: '张开皮翼 · 翼龙', desc: '超长指骨撑起翼膜，成为最早翱翔天际的脊椎动物（白垩纪小行星撞击时将更难熬！）。',
      effects: { rate_atp: 1.1, click: 1.12, cap_all: 0.94 }, pro: '率先飞天', con: '撞击危机最严峻',
      stage: 'pterosaur', stageLabel: '翼龙', scene: 'map_meso_forest', ageMa: 228, crisis: 'permian'
    },
    {
      id: 'leaf_gecko', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'gecko',
      name: '爬墙变色 · 壁虎族', desc: '微米级吸盘足掌攀行绝壁，体表隐匿变色。',
      effects: { drain: 0.8, click: 1.12 }, pro: '攀岩伪装', con: '畏惧严寒', scene: 'map_ceno_grassland', ageMa: 40
    },
    {
      id: 'leaf_tortoisan', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'tortoisan',
      name: '背上硬壳 · 陆龟族', desc: '背负厚重骨甲长寿沉稳，擅长深层筑城与采石。',
      effects: { cap_all: 1.1, global: 0.96 }, pro: '重甲长寿', con: '节奏沉缓', scene: 'map_ceno_grassland', ageMa: 40
    },
    {
      id: 'bird', prereqs: ['sau_dinosaur'], mix: 'dpab',
      name: '羽毛与翅膀 · 鸟类', desc: '小型带羽恐龙演化恒温飞翼，熬过白垩纪末小行星撞击！',
      effects: { rate_atp: 1.12, click: 1.12 }, stage: 'bird', stageLabel: '鸟类', scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'leaf_corvid', prereqs: ['bird'], mix: 'dpab', isLeaf: true, species: 'corvid',
      name: '鸦族 · 巧嘴智禽', desc: '高密神经元禽脑，善用喙部造物、储粮与高空通商。',
      effects: { rate_dna: 1.1, cap_all: 1.06 }, ageMa: 10
    },
    {
      id: 'ptero_glide', prereqs: ['sau_pterosaur'], mix: 'dpab',
      name: '中空骨与翼膜', desc: '骨骼极端轻量化，乘海岸热气流滑翔千里（迎战白垩纪末小行星撞击！）。',
      effects: { rate_atp: 1.12, global: 1.04 }, stage: 'pterosaur_glide', stageLabel: '乘风滑翔', scene: 'map_ceno_coast', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'leaf_pterosaur', prereqs: ['ptero_glide'], mix: 'dpab', isLeaf: true, species: 'pterosaur',
      name: '翼龙族 · 跨海滑翔', desc: '熬过撞击黑夜的最后翼龙支系，张开巨翼跨越海峡高山。',
      effects: { click: 1.12, rate_atp: 1.08 }, scene: 'map_ceno_coast', ageMa: 20
    },

    // ==================== 植物路线（4 物种） ====================
    {
      id: 'plant_multicell', kind: 'tech', route: 'plant', kingdom: 'plant', tier: 6,
      name: '多细胞藻类', prereqs: ['aerobic_respiration', 'kingdom_plant'], cost: { dna: 185, protein: 135, atp: 85 },
      desc: '藻细胞彼此联结成片共沐阳光！解锁「生物质」与 Tier 2 藻植早期构造，迎战全球冰封。',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '多细胞藻类', scene: 'map_ep4_cambrian', ageMa: 750, crisis: 'snowball'
    },
    {
      id: 'plant_kelp', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pa', flags: ['neural'],
      name: '留在海里 · 巨藻', desc: '扎根浅海岩礁向海面伸展巨大藻叶，通向深海巨藻族。',
      effects: { rate_rna: 1.12, rate_atp: 1.08, cap_all: 0.94 }, pro: '绝不缺水', con: '须抗巨浪',
      stage: 'kelp', stageLabel: '巨藻', habitat: 'water', scene: 'map_kelp_forest', ageMa: 480
    },
    {
      id: 'plant_moss', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pb', flags: ['neural'],
      name: '登陆 · 苔藓', desc: '角质表皮锁水攀上潮湿岸岩，成为陆地第一批绿色拓荒者！',
      effects: { rate_biomass: 1.14, cap_all: 1.06, rate_rna: 0.93 }, pro: '独享陆表阳光', con: '初期畏旱',
      stage: 'land_plant', stageLabel: '登陆苔藓', habitat: 'land', scene: 'map_early_land', ageMa: 470
    },
    {
      id: 'kelp_float', prereqs: ['plant_kelp'], mix: 'pa',
      name: '气囊浮叶', desc: '叶基鼓起气囊托举冠层浮向阳光海面（触发奥陶纪末冰期）。',
      effects: { cap_all: 1.08 }, stage: 'kelp_float', stageLabel: '气囊浮叶', ageMa: 445, crisis: 'ord_ice'
    },
    {
      id: 'kelp_forest', prereqs: ['kelp_float'], mix: 'pab',
      name: '海底森林', desc: '连绵巨藻织成海底立体森林（步入 Tier 3 进阶植物构造，触发泥盆纪海洋缺氧，海藻自产氧减产大减！）。',
      effects: { rate_biomass: 1.14, rate_atp: 1.08 }, stage: 'kelp_forest', stageLabel: '海底森林', ageMa: 372, crisis: 'anoxia'
    },
    {
      id: 'kelp_sense', prereqs: ['kelp_forest'], mix: 'dab',
      name: '潮汐感知', desc: '整片巨藻林同步感知潮汐与涌升流节律。',
      effects: { rate_dna: 1.12, global: 1.04 }, stage: 'kelp_sense', stageLabel: '潮汐感知', ageMa: 330
    },
    {
      id: 'leaf_laminarian', prereqs: ['kelp_sense'], mix: 'dpab', isLeaf: true, species: 'laminarian',
      name: '巨藻族 · 海底森林', desc: '连成一体的海底巨藻森林通过生物电共振孕育集体智慧。',
      effects: { cap_all: 1.06, rate_rna: 1.08 }, habitat: 'water', ageMa: 300
    },
    {
      id: 'plant_vascular', prereqs: ['plant_moss'], mix: 'pab',
      name: '维管植物 · 长出茎', desc: '体内分化出输水维管束与木质纤维（步入 Tier 3 进阶植物构造），越长越高！',
      effects: { rate_biomass: 1.12, rate_rna: 1.1 }, stage: 'vascular', stageLabel: '维管植物', scene: 'map_sil_tidal', ageMa: 400
    },
    {
      id: 'plant_tree', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dab',
      name: '长成大树', desc: '粗壮木质树干冲向云霄独占整片阳光，通向巨木族。',
      effects: { cap_all: 1.12, scale: 1.04 }, pro: '巍峨高大', con: '成长偏慢',
      stage: 'tree', stageLabel: '树木', scene: 'map_carb_swamp', ageMa: 360
    },
    {
      id: 'plant_succulent', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dpb',
      name: '肉质储水 · 多肉', desc: '肥厚多汁肉质茎储水抗旱挺进荒漠，通向仙人掌族。',
      effects: { cap_all: 1.06, drain: 0.7, rate_biomass: 0.93 }, pro: '极度耐旱', con: '生长偏慢',
      stage: 'succulent', stageLabel: '多肉植物', scene: 'map_perm_basin', ageMa: 270
    },
    {
      id: 'plant_carnivorous', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'pab',
      name: '会抓虫 · 食虫植物', desc: '叶片特化为捕虫机关在贫瘠湿地补充氮磷，通向捕蝇草族。',
      effects: { click: 1.2, loot: 1.18, cap_all: 0.94 }, pro: '主动捕虫', con: '依赖湿地',
      stage: 'carnivorous_plant', stageLabel: '食虫植物', scene: 'map_meso_forest', ageMa: 90
    },
    {
      id: 'tree_roots', prereqs: ['plant_tree'], mix: 'dpb',
      name: '根系连网', desc: '地下根系互连交换水分、矿质与化学讯号。',
      effects: { global: 1.05, rate_dna: 1.1 }, stage: 'tree_roots', stageLabel: '根系连网', ageMa: 300
    },
    {
      id: 'tree_heart', prereqs: ['tree_roots'], mix: 'dab',
      name: '坚硬心材', desc: '树干核心硬化耐腐抗火（触发二叠纪末大灭绝）。',
      effects: { cap_all: 1.08 }, stage: 'tree_heart', stageLabel: '坚硬心材', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'leaf_arborean', prereqs: ['tree_heart'], mix: 'dpab', isLeaf: true, species: 'arborean',
      name: '巨木族 · 千年古木', desc: '根系交织成整片古林，长老寿命跨越千年铭记历史。',
      effects: { cap_all: 1.06, rate_dna: 1.08 }, scene: 'map_meso_forest', ageMa: 150
    },
    {
      id: 'succ_store', prereqs: ['plant_succulent'], mix: 'pab',
      name: '厚皮储水', desc: '蜡质厚皮滴水不漏（触发二叠纪末大灭绝）。',
      effects: { cap_all: 1.08 }, stage: 'succ_store', stageLabel: '厚皮储水', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'succ_spines', prereqs: ['succ_store'], mix: 'dab',
      name: '叶子变刺', desc: '叶片退化为密布尖刺，既节水又防啃食。',
      effects: { drain: 0.75, loot: 1.15 }, stage: 'succ_spines', stageLabel: '叶子变刺', ageMa: 120
    },
    {
      id: 'leaf_cactoid', prereqs: ['succ_spines'], mix: 'dpab', isLeaf: true, species: 'cactoid',
      name: '仙人掌族 · 荒漠储水', desc: '在最炙热干旱的荒漠深扎根脉，一场甘霖足撑数月。',
      effects: { drain: 0.82, cap_all: 1.06 }, scene: 'map_perm_basin', ageMa: 30
    },
    {
      id: 'carn_trap', prereqs: ['plant_carnivorous'], mix: 'pab',
      name: '夹子叶', desc: '双瓣带齿捕虫夹遇触瞬间闭合。',
      effects: { click: 1.15 }, stage: 'carn_trap', stageLabel: '夹子叶', ageMa: 80
    },
    {
      id: 'carn_signal', prereqs: ['carn_trap'], mix: 'dab',
      name: '电信号', desc: '叶脉传导类神经动作电位，反应快若闪电（经历白垩纪末小行星撞击）。',
      effects: { rate_dna: 1.12 }, stage: 'carn_signal', stageLabel: '电信号', scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'leaf_dionaean', prereqs: ['carn_signal'], mix: 'dpab', isLeaf: true, species: 'dionaean',
      name: '捕蝇草族 · 电闪捕手', desc: '靠动作电位高速协同的捕食植物智慧体。',
      effects: { click: 1.12, loot: 1.12 }, ageMa: 30
    },

    // ==================== 真菌路线（3 物种） ====================
    {
      id: 'fungi_hyphae', kind: 'tech', route: 'fungi', kingdom: 'fungi', tier: 6,
      name: '菌丝', prereqs: ['aerobic_respiration', 'kingdom_fungi'], cost: { dna: 185, protein: 135, atp: 85 },
      desc: '细胞连成细长菌丝四处钻探分解！解锁「生物质」与 Tier 2 菌丝网络构造，迎战全球冰封。',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '菌丝体', scene: 'map_ep4_cambrian', ageMa: 750, crisis: 'snowball'
    },
    {
      id: 'fungi_lichen', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pa', flags: ['neural'],
      name: '和藻类搭伙 · 地衣', desc: '菌丝包裹绿藻互利共生，光秃岩石与极地皆可存活（免疫冰期，通向地衣族）。',
      effects: { rate_atp: 1.12, cap_all: 1.06, snow_immune: true, rate_biomass: 0.9 }, pro: '百毒不侵耐寒', con: '生长偏慢',
      stage: 'lichen', stageLabel: '地衣', habitat: 'land', scene: 'map_early_land', ageMa: 480
    },
    {
      id: 'fungi_land', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pb', flags: ['neural'],
      name: '登陆 · 腐生', desc: '随早期陆地植物共同登岸分解枯枝残骸，通向地下菌网或伞菌族。',
      effects: { loot: 1.18, rate_biomass: 1.12, rate_atp: 0.93 }, pro: '腐殖丰沛', con: '依赖残骸',
      stage: 'land_fungi', stageLabel: '登陆真菌', habitat: 'land', scene: 'map_early_land', ageMa: 460
    },
    {
      id: 'lichen_rock', prereqs: ['fungi_lichen'], mix: 'pa',
      name: '溶石成土', desc: '分泌有机酸溶蚀裸岩化为地球第一层土壤（步入 Tier 3 进阶真菌构造）。',
      effects: { rate_protein: 1.14 }, stage: 'lichen_rock', stageLabel: '溶石成土', ageMa: 420
    },
    {
      id: 'lichen_extreme', prereqs: ['lichen_rock'], mix: 'pab',
      name: '极限求生', desc: '休眠抗干抗冻，逢雨即复生（触发二叠纪末大灭绝，地衣减产大幅减轻！）。',
      effects: { cap_all: 1.1 }, stage: 'lichen_extreme', stageLabel: '极限求生', ageMa: 252, crisis: 'permian'
    },
    {
      id: 'lichen_spread', prereqs: ['lichen_extreme'], mix: 'dab',
      name: '粉芽繁殖', desc: '随风播撒菌藻共生粉芽，迅速占领高山与极地。',
      effects: { global: 1.05 }, stage: 'lichen_spread', stageLabel: '粉芽繁殖', ageMa: 120
    },
    {
      id: 'leaf_lichenoid', prereqs: ['lichen_spread'], mix: 'dpab', isLeaf: true, species: 'lichenoid',
      name: '地衣族 · 石上先锋', desc: '从冰原到荒漠绝壁皆可安家的顽强共生先锋。',
      effects: { cap_all: 1.06, rate_protein: 1.08 }, scene: 'map_early_land', ageMa: 40
    },
    {
      id: 'fungi_prototaxites', prereqs: ['fungi_land'], mix: 'pab',
      name: '原杉藻巨柱', desc: '矗立志留纪大地的数米高巨型真菌柱（步入 Tier 3 进阶真菌构造）！',
      effects: { cap_all: 1.08, rate_biomass: 1.08 }, stage: 'prototaxites', stageLabel: '原杉藻巨柱', ageMa: 420
    },
    {
      id: 'fungi_woodrot', prereqs: ['fungi_prototaxites'], mix: 'dab',
      name: '分解木头', desc: '率先演化出木质素分解酶，遍地倒木化作无尽盛宴。',
      effects: { loot: 1.18, rate_rna: 1.1 }, stage: 'woodrot', stageLabel: '分解木头', scene: 'map_fungal_underworld', ageMa: 300
    },
    {
      id: 'fungi_net', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'dpb',
      name: '地下大网', desc: '菌丝绵延数里与树根互联互通，通向菌网族。',
      effects: { cap_all: 1.1, global: 1.04, click: 0.9 }, pro: '整片林网一体', con: '避光蛰伏',
      stage: 'fungi_net', stageLabel: '地下菌网', ageMa: 250
    },
    {
      id: 'fungi_cap', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'pab',
      name: '冒出伞盖', desc: '林下撑起无数巨型子实体播撒孢子云，通向伞菌族。',
      effects: { rate_biomass: 1.14, loot: 1.15, cap_all: 0.94 }, pro: '扩张迅猛', con: '子实体脆弱',
      stage: 'mushroom', stageLabel: '伞菌', ageMa: 250
    },
    {
      id: 'net_dark', prereqs: ['fungi_net'], mix: 'dab',
      name: '撞击后的黑暗', desc: '小行星撞击令大地陷入黑暗、古木成片倒伏——地下菌网迎来前所未有的腐木盛宴！',
      effects: { rate_biomass: 1.1 }, stage: 'fungi_net_dark', stageLabel: '撞击后的黑暗', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'cap_dark', prereqs: ['fungi_cap'], mix: 'dab',
      name: '撞击后的黑暗', desc: '小行星撞击遮蔽天日，遍地倒木让蘑菇铺满整个大陆！',
      effects: { rate_biomass: 1.1 }, stage: 'mushroom_dark', stageLabel: '撞击后的黑暗', ageMa: 66, crisis: 'impact'
    },
    {
      id: 'leaf_mycelial', prereqs: ['net_dark'], mix: 'dpab', isLeaf: true, species: 'mycelial',
      name: '菌网族 · 地下大网', desc: '整片森林地下的菌丝神经网合一觉醒，一处异动全网皆知。',
      effects: { global: 1.04, cap_all: 1.06 }, scene: 'map_fungal_underworld', ageMa: 20
    },
    {
      id: 'leaf_agaric', prereqs: ['cap_dark'], mix: 'dpab', isLeaf: true, species: 'agaric',
      name: '伞菌族 · 孢子云', desc: '随风飘散的孢子云与林下伞盖群构成高速扩张的真菌文明。',
      effects: { rate_biomass: 1.08, loot: 1.12 }, scene: 'map_fungal_underworld', ageMa: 20
    }
  ];

  // =========================================================================
  // 5. 节点效果合并规则与自动成本均衡计算（与原版 game.js 同源，保证长短路线总耗时一致！）
  // =========================================================================
  const EFFECT_RULES = {
    rate_rna: 'mul', rate_dna: 'mul', rate_protein: 'mul', rate_atp: 'mul', rate_biomass: 'mul',
    cap_all: 'mul', global: 'mul', click: 'mul', loot: 'mul', scale: 'mul', drain: 'mul',
    dna_click_cost: 'mul', dna_click_gain: 'mul', click_rna_base: 'max', snow_immune: 'flag'
  };
  const EFFECT_DEFAULTS = { click_rna_base: 1 };
  const AUTO_COST_BASE0  = { dna: 165, protein: 125, atp: 85,  biomass: 105 };
  const AUTO_COST_BASE10 = { dna: 1420, protein: 1120, atp: 1220, biomass: 1040 };
  const MIX_RES = { d: 'dna', p: 'protein', a: 'atp', b: 'biomass' };

  const EVO_STRUCT_BY_ID = Object.fromEntries(EVO_STRUCTURES.map(s => [s.id, s]));
  const EVO_NODE_BY_ID = {};
  const EVO_CHILDREN = {};
  const LEAF_BY_SPECIES = {};

  (function finalizeEvoNodes() {
    for (const n of EVO_NODES) {
      if (!n.kind) n.kind = n.group ? 'fork' : 'tech';
      EVO_NODE_BY_ID[n.id] = n;
    }
    const INHERIT = ['route', 'kingdom', 'habitat'];
    for (const n of EVO_NODES) {
      if (n.isLeaf) {
        n.finale = true;
        if (!n.stage) n.stage = 'sapient';
      }
      const p0 = EVO_NODE_BY_ID[(n.prereqs || [])[0]];
      if (p0) {
        for (const k of INHERIT) {
          if (n[k] == null && p0[k] != null) n[k] = p0[k];
        }
      }
      if (n.tier == null) {
        n.tier = 1 + Math.max(0, ...(n.prereqs || []).map(p => (EVO_NODE_BY_ID[p] && EVO_NODE_BY_ID[p].tier) || 0));
      }
      if (n.isLeaf && n.species) LEAF_BY_SPECIES[n.species] = n;
      for (const p of (n.prereqs || [])) {
        (EVO_CHILDREN[p] = EVO_CHILDREN[p] || []).push(n.id);
      }
    }
    const depth = {};
    const getDepth = (n) => {
      if (depth[n.id] != null) return depth[n.id];
      const ps = (n.prereqs || []).map(p => EVO_NODE_BY_ID[p]).filter(p => p && p.mix);
      depth[n.id] = 1 + Math.max(0, ...ps.map(getDepth));
      return depth[n.id];
    };
    const leavesUnder = (id, acc = new Set()) => {
      const n = EVO_NODE_BY_ID[id];
      if (n.isLeaf) acc.add(id);
      for (const c of (EVO_CHILDREN[id] || [])) leavesUnder(c, acc);
      return acc;
    };
    for (const n of EVO_NODES) {
      if (!n.mix || n.cost) continue;
      const d = getDepth(n);
      const leaves = [...leavesUnder(n.id)].map(id => getDepth(EVO_NODE_BY_ID[id]));
      if (!leaves.length) leaves.push(d);
      const L = leaves.reduce((s, N) => s + 10 * d / N, 0) / leaves.length;
      const w = n.isLeaf ? 1.0 : leaves.reduce((s, N) => s + Math.pow(5.5 / N, 0.85), 0) / leaves.length;
      n.cost = {};
      for (const ch of n.mix) {
        const r = MIX_RES[ch];
        if (!r) continue;
        const v = w * AUTO_COST_BASE0[r] * Math.pow(AUTO_COST_BASE10[r] / AUTO_COST_BASE0[r], L / 10);
        n.cost[r] = Math.round(v / 5) * 5;
      }
    }
  })();

  // =========================================================================
  // 6. 6 场地质大灭绝与演化危机（带路线专属 variant 与永久适应奖励）
  // =========================================================================
  const EVO_CRISES = {
    oxidation: {
      id: 'oxidation', title: '大氧化 · 氧气危机', ageMa: 2420, scene: 'map_crisis_oxygen',
      penaltyDesc: '游离氧中毒：RNA 与蛋白质产出 -30%',
      desc: '蓝藻释放巨量氧气引发生物大氧化中毒！先研究「有氧呼吸」，再耗蛋白质与 ATP 适应氧气。',
      resolveCost: { protein: 45, atp: 30 },
      reqNodes: ['aerobic_respiration'], requires: [], gate: false,
      penaltyRates: { rna: 0.70, protein: 0.70 }, rewardAdd: 0.06,
      rewardLog: '成功适应氧气！氧气不再有毒，Era 0 危机适应总产出 +6%。'
    },
    snowball: {
      id: 'snowball', title: '全球冰封（雪球地球）', ageMa: 720, scene: 'map_crisis_snowball',
      penaltyDesc: '海面结冰：RNA/DNA/蛋白/生物质产出 -35%',
      desc: '地球冻成雪球！消耗 ATP 与生物质合成抗冻蛋白扛过冰河期。',
      resolveCost: { atp: 110, biomass: 65 },
      reqNodes: [], requires: ['oxidation'], gate: false,
      penaltyRates: { rna: 0.65, dna: 0.65, protein: 0.65, biomass: 0.65 },
      immuneEffect: 'snow_immune', rewardAdd: 0.06,
      rewardLog: '成功熬过全球冰封！冰川消融带来丰沛矿质，Era 0 危机适应总产出 +6%。'
    },
    ord_ice: {
      id: 'ord_ice', title: '奥陶纪末冰期', ageMa: 445, scene: 'map_crisis_ord_ice',
      penaltyDesc: '海退变冷：RNA/蛋白/生物质产出 -30%（阻断进化直到渡过）',
      desc: '大陆冰川扩张令海平面骤降、浅海大片干涸，渡过前无法推进后续进化。',
      resolveCost: { atp: 200, biomass: 145 },
      reqNodes: [], requires: ['snowball'], gate: true,
      penaltyRates: { rna: 0.70, protein: 0.70, biomass: 0.70 },
      immuneEffect: 'snow_immune', rewardAdd: 0.06,
      rewardLog: '熬过奥陶纪末冰期！幸存者占据空白浅海，Era 0 危机适应总产出 +6%。'
    },
    anoxia: {
      id: 'anoxia', title: '泥盆纪晚期海洋缺氧', ageMa: 372, scene: 'map_crisis_anoxia',
      penaltyDesc: '海水缺氧：ATP -40%、生物质 -30%、蛋白 -20%（海藻路线大减）',
      desc: '陆上植物冲刷巨量养分入海引发富营养缺氧，渡过前无法继续进化。',
      resolveCost: { atp: 270, protein: 210 },
      reqNodes: [], requires: ['snowball'], gate: true,
      penaltyRates: { atp: 0.60, biomass: 0.70, protein: 0.80 }, rewardAdd: 0.06,
      rewardLog: '撑过泥盆纪海洋缺氧！海水重新清澈，Era 0 危机适应总产出 +6%。',
      variantKind: 'anoxia_plant'
    },
    permian: {
      id: 'permian', title: '二叠纪末大灭绝', ageMa: 252, scene: 'map_crisis_permian',
      penaltyDesc: '超级火山与海洋酸化：全资源产出 -40%（地衣路线仅 -20%）',
      desc: '西伯利亚暗色岩火山喷发数十万年，九成物种陨落，必须咬牙挺过！',
      resolveCost: { dna: 360, atp: 400, biomass: 310 },
      reqNodes: [], requires: ['snowball'], gate: true,
      penaltyRates: { rna: 0.60, dna: 0.60, protein: 0.60, atp: 0.60, biomass: 0.60 }, rewardAdd: 0.06,
      rewardLog: '挺过史上最惨烈的二叠纪末大灭绝！空旷大陆任你开拓，Era 0 危机适应总产出 +6%。',
      variantKind: 'permian_lichen'
    },
    impact: {
      id: 'impact', title: '白垩纪末小行星撞击', ageMa: 66, scene: 'map_crisis_impact',
      penaltyDesc: '撞击黑夜：全产出 -45%（真菌享腐木盛宴 +30%！翼龙加剧至 -55%）',
      desc: '巨型小行星撞击海湾，尘埃遮蔽阳光数年，非鸟恐龙时代落幕！',
      resolveCost: { dna: 430, atp: 480, biomass: 390 },
      reqNodes: [], requires: ['snowball'], gate: true,
      penaltyRates: { rna: 0.55, dna: 0.55, protein: 0.55, atp: 0.55, biomass: 0.55 }, rewardAdd: 0.06,
      rewardLog: '熬过白垩纪末撞击黑夜！阳光重返大地，Era 0 危机适应总产出 +6%。',
      variantKind: 'impact_fungi_ptero'
    }
  };

  // =========================================================================
  // 7. 3 大自由基因分配通道、史前季节节律、天敌威胁与 6 项三选一生态事件
  // =========================================================================
  const GENE_CHANNELS = [
    { id: 'replication', name: '加速复制', desc: '每点：RNA、DNA 自动产出 +8%' },
    { id: 'synthesis',   name: '加速长身体', desc: '每点：蛋白质、生物质自动产出 +9%' },
    { id: 'bioenergy',   name: '强化供能', desc: '每点：ATP +10%，全资源上限 +4%' }
  ];

  const EVO_SEASONS = [
    { id: 'bloom',   name: '暖流繁盛期', rnaMult: 1.08, atpMult: 1.04 },
    { id: 'thermal', name: '热泉活跃期', rnaMult: 1.00, atpMult: 1.12 },
    { id: 'drift',   name: '洋流平缓期', rnaMult: 1.02, atpMult: 1.00 },
    { id: 'chill',   name: '寒流沉降期', rnaMult: 0.94, atpMult: 0.96 }
  ];

  const EVO_THREATS = {
    cell:         { id: 'phage',        name: '红晶噬菌体',   hp: 3, drainPct: 0.18, lootRes: ['rna', 'dna'],               verb: '清除病毒' },
    animal_early: { id: 'anomalocaris', name: '寒武纪奇虾',   hp: 4, drainPct: 0.18, lootRes: ['protein', 'biomass', 'dna'], verb: '驱赶奇虾' },
    plant_early:  { id: 'grazer_urchin',name: '啃藻海胆群',   hp: 4, drainPct: 0.16, lootRes: ['rna', 'biomass', 'atp'],     verb: '驱散海胆' },
    fungi_early:  { id: 'rival_mold',   name: '竞争霉菌团',   hp: 4, drainPct: 0.16, lootRes: ['protein', 'rna', 'biomass'], verb: '压制竞争菌' },
    animal_land:  { id: 'land_predator',name: '荒野掠食兽',   hp: 5, drainPct: 0.18, lootRes: ['protein', 'biomass', 'atp'], verb: '反击掠食者' },
    animal_sea:   { id: 'sea_nautiloid',name: '巨型直壳巨螺', hp: 5, drainPct: 0.18, lootRes: ['protein', 'biomass', 'dna'], verb: '击退巨螺' },
    plant_adv:    { id: 'leaf_borer',   name: '食叶虫群',     hp: 5, drainPct: 0.16, lootRes: ['biomass', 'atp', 'dna'],     verb: '毒腺驱虫' },
    fungi_adv:    { id: 'fungus_beetle',name: '食菌甲虫群',   hp: 5, drainPct: 0.16, lootRes: ['biomass', 'protein', 'dna'], verb: '化学驱虫' }
  };

  const EVO_ECO_EVENTS = [
    {
      id: 'hgt_window', name: '基因水平转移窗口', tag: '遗传奇遇',
      desc: '周边解体菌群释放游离质粒与有利基因片段，迎来罕见的跨谱系水平基因转移窗口。',
      burstRes: 'dna', burstLabel: '触发质粒复制共振', permKey: 'global', permAdd: 0.015, permLabel: '深度整合外源片段（永久总产出 +1.5%）'
    },
    {
      id: 'meteor_organics', name: '陨石有机微粒降落', tag: '天外馈赠',
      desc: '碳质球粒陨石在高层大气解体，富含氨基酸与核碱基的宇宙尘埃缓缓沉降。',
      burstRes: 'protein', burstLabel: '定向合成外星氨基酸', permKey: 'cap', permAdd: 0.025, permLabel: '磷脂星尘结构强化（永久全上限 +2.5%）'
    },
    {
      id: 'ocean_storm_mix', name: '古海洋风暴混合', tag: '大气翻涌',
      desc: '超级气旋掀起深层上升流，把沉积千年的磷氮养分与矿物质翻涌上来。',
      burstRes: 'biomass', burstLabel: '乘上升流抢占先机', permKey: 'global', permAdd: 0.015, permLabel: '锻造抗逆风暴基因（永久总产出 +1.5%）'
    },
    {
      id: 'intertidal_niche', name: '潮间带新生态位', tag: '生态扩张',
      desc: '板块抬升造就阳光充沛的浅滩潮间带，藏着尚未被竞争者占据的新生态位。',
      burstRes: 'all', burstLabel: '派遣先锋群落拓殖', permKey: 'biomass', permAdd: 0.025, permLabel: '特化耐潮汐节律基因（永久生物质 +2.5%）'
    },
    {
      id: 'symbiotic_bloom', name: '共生微生物集群', tag: '互利共生',
      desc: '固氮蓝菌与化能微生物聚集成群，愿与宿主建立互利能量交换协议。',
      burstRes: 'atp', burstLabel: '缔结能量共生协议', permKey: 'atp', permAdd: 0.025, permLabel: '铭刻长期共生通道（永久 ATP +2.5%）'
    },
    {
      id: 'paleo_warm_spike', name: '古气候暖期突变', tag: '气候跃迁',
      desc: '甲烷水合物短暂释放引发古气候暖期跃升，生化反应速率全面攀升。',
      burstRes: 'all', burstLabel: '借暖期全速冲刺', permKey: 'cap', permAdd: 0.02, permLabel: '演化耐热蛋白折叠（永久全上限 +2%）'
    }
  ];
  const EVO_ECO_EVENT_BY_ID = Object.fromEntries(EVO_ECO_EVENTS.map(e => [e.id, e]));
  const ECO_MOMENTUM_CAPS = { global: 0.08, cap: 0.12, rna: 0.14, dna: 0.14, protein: 0.14, atp: 0.14, biomass: 0.14 };

  // =========================================================================
  // 8. 星球地质矿脉词缀（8 种硬科幻行星地质特征，作用于 Era 1–3 地貌与副产）
  // =========================================================================
  const PLANET_AFFIXES = [
    {
      id: 'rich_copper_crust', name: '富铜地壳带', oceanName: '富铜黑烟囱带',
      desc: '地壳铜脉富集（铜矿与矿井 +24%），但表层黏土略稀（黏土 -10%）',
      mods: { oreMult: 1.18 }, nodeMults: { copper: 1.24, clay: 0.90 }
    },
    {
      id: 'magnetic_iron_core', name: '高密磁铁地核', oceanName: '高密磁铁洋壳',
      desc: '重金属沉积丰富（铁矿 +26%、高炉钢 +10%），重型建筑石料耗费 +6%',
      mods: { oreMult: 1.12, metalCraftMult: 1.10, stoneBuildCostMult: 1.06 }, nodeMults: { iron_ore: 1.26 }
    },
    {
      id: 'kaolin_alluvium', name: '高岭黏土河谷', oceanName: '硅藻软泥盆地',
      desc: '冲积黏土与硅砂极丰富（黏土 +30%、硅砂 +25%），陶砖与光学玻璃起跳极快',
      mods: { glassCraftMult: 1.14 }, nodeMults: { clay: 1.30, silica: 1.25 }
    },
    {
      id: 'ancient_carbon_basin', name: '古生代富煤盆地', oceanName: '深海甲烷硫碳带',
      desc: '碳氢/煤层厚重（采煤 +28%、焦油副产 +20%），大气负载恢复略慢',
      mods: { coalMult: 1.28 }, nodeMults: { coal: 1.28, tar: 1.20 }, ecoAtmoDrainMult: 1.10
    },
    {
      id: 'quartz_prism_ridge', name: '石英晶体山脊', oceanName: '海底晶石海脊',
      desc: '硅砂与天然晶体遍布（硅砂 +35%、观象科研 +12%），木材偏少 -8%',
      mods: { knowledgeMult: 1.12, lumberMult: 0.92 }, nodeMults: { silica: 1.35, stone: 1.14 }
    },
    {
      id: 'tin_placer_delta', name: '古河锡砂三角洲', oceanName: '洋流重砂海扇',
      desc: '冲积锡砂与商运河道交错（锡砂 +32%、商运 +14%）',
      mods: { tradeVolumeMult: 1.14 }, nodeMults: { tin: 1.32, copper: 1.10 }
    },
    {
      id: 'lush_biosphere', name: '高氧丰饶生物圈', oceanName: '富营养涌升流海',
      desc: '生物量恢复极快（地表肥力回复 +30%、食源与木材 +14%），金属矿脉偏深 -8%',
      mods: { foodMult: 1.14, lumberMult: 1.14, oreMult: 0.92 }, ecoBiomassRegenMult: 1.30
    },
    {
      id: 'geothermal_rift', name: '活跃地热裂谷', oceanName: '超临界热泉洋脊',
      desc: '天然地热压差丰沛（冶炼与精制 +12%、水文/热能负载抗性提升），轻微地质震动令建筑造价 +4%',
      mods: { craftMult: 1.12, buildCostMult: 1.04 }, nodeMults: { copper: 1.12, iron_ore: 1.12 }, ecoHydroDrainMult: 0.85
    }
  ];
  const AFFIX_BY_ID = Object.fromEntries(PLANET_AFFIXES.map(a => [a.id, a]));

  // 计算抵达某节点（或某物种终点）的拓扑前置链（含自己）
  const PATH_CACHE = {};
  function getPathToEvoNode(nodeId) {
    if (PATH_CACHE[nodeId]) return PATH_CACHE[nodeId];
    const out = [];
    const seen = new Set();
    const walk = (id) => {
      if (seen.has(id)) return;
      const n = EVO_NODE_BY_ID[id];
      if (!n) return;
      seen.add(id);
      for (const p of (n.prereqs || [])) walk(p);
      out.push(id);
    };
    walk(nodeId);
    PATH_CACHE[nodeId] = out;
    return out;
  }

  function getEvolutionPathForSpecies(speciesId) {
    const leaf = LEAF_BY_SPECIES[speciesId];
    return leaf ? getPathToEvoNode(leaf.id).slice() : [];
  }

  function getStructureDisplayForEvo(def, ev) {
    if (!def) return { name: '', tag: '', desc: '', effectDesc: '' };
    const t = (ev && ev.techs) || {};
    if (def.id === 'plt_canopy') {
      if (t.plant_carnivorous || t.leaf_dionaean) {
        return { name: '捕虫夹阵', tag: '捕虫', desc: '灵敏带齿的捕虫夹连成一片，既晒太阳又能合拢捕虫补肥。', effectDesc: def.effectDesc };
      }
      if (t.plant_succulent || t.leaf_cactoid) {
        return { name: '厚皮储水茎', tag: '储水', desc: '肥厚多汁的绿色肉质茎，锁住每一滴雨水持续光合生长。', effectDesc: def.effectDesc };
      }
      if (t.plant_kelp || t.leaf_laminarian) {
        return { name: '巨藻浮叶冠', tag: '光合', desc: '由气囊托到海面的绵长巨藻叶片，尽收整片海域阳光。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'plt_defense') {
      if (t.plant_carnivorous || t.leaf_dionaean) {
        return { name: '捕虫毒腺与诱捕', tag: '捕虫防啃', desc: '散发蜜香诱捕飞虫并分泌酸液消化养分、驱赶害虫。', effectDesc: def.effectDesc };
      }
      if (t.plant_succulent || t.leaf_cactoid) {
        return { name: '荒漠刺甲', tag: '防啃抗虫', desc: '密布坚硬尖刺，自动挡住啃食害虫并锁住宝贵水分。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'fng_fruiting' && (t.fungi_lichen || t.leaf_lichenoid)) {
      return { name: '共生叶状体', tag: '共生', desc: '真菌与绿藻紧密交织的耐旱叶状体，贴着裸岩也能稳健扩张。', effectDesc: def.effectDesc };
    }
    return { name: def.name, tag: def.tag, desc: def.desc, effectDesc: def.effectDesc };
  }

  function formatAgeMa(ageMa) {
    const v = Number(ageMa) || 0;
    if (v >= 100) return (v / 100).toFixed(2).replace(/\.?0+$/, '') + ' 亿年前';
    if (v >= 1) return Math.round(v * 10) / 10 + '00 万年前';
    return Math.max(10, Math.round(v * 100)) + ' 万年前';
  }

  function seededPick(seed, list) {
    const s = Math.abs(Math.floor(Number(seed) || 104729));
    return list[s % list.length];
  }

  return {
    EVO_RESOURCES,
    EVO_RES_BY_ID,
    getEvoResourceSub,
    STRUCTURE_REALM_TITLES,
    EVO_STRUCTURES,
    EVO_STRUCT_BY_ID,
    EVO_GROUPS,
    EVO_NODES,
    EVO_NODE_BY_ID,
    EVO_CHILDREN,
    LEAF_BY_SPECIES,
    EFFECT_RULES,
    EFFECT_DEFAULTS,
    EVO_CRISES,
    GENE_CHANNELS,
    EVO_SEASONS,
    EVO_THREATS,
    EVO_ECO_EVENTS,
    EVO_ECO_EVENT_BY_ID,
    ECO_MOMENTUM_CAPS,
    PLANET_AFFIXES,
    AFFIX_BY_ID,
    getPathToEvoNode,
    getEvolutionPathForSpecies,
    getStructureDisplayForEvo,
    formatAgeMa,
    seededPick
  };
});
