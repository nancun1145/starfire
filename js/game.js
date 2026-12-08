(function () {
      'use strict';

      /* =====================================================================
       * 1. GAME DATA TABLES (8–15 Min Evolve Pacing + Bug-Free Formulas)
       * ===================================================================== */
      // v5：进化树改成数据驱动（EVO_NODES）。旧存档结构不兼容，直接丢弃（见 migrateSave）。
      const SAVE_KEY = 'starfire_era0_v5';
      const SAVE_VERSION = 5;
      const LEGACY_KEYS = ['epoch_genesis_era0_v4', 'epoch_genesis_era0_v3', 'epoch_genesis_era0_v2'];

      const getPrestige = () => (typeof window !== 'undefined' && window.STARFIRE_PRESTIGE) ? window.STARFIRE_PRESTIGE : null;
      const pGlobalMult   = () => { const p = getPrestige(); return p ? p.getGlobalMult() : 1.0; };
      const pCreepDelta   = () => { const p = getPrestige(); return p ? p.getCreepDelta() : 0.0; };
      const pStorageMult  = () => { const p = getPrestige(); return p ? p.getStorageMult() : 1.0; };
      const pEvoCostMult  = () => { const p = getPrestige(); return p ? p.getEvoCostMult() : 1.0; };
      const pEvoRapidMult = () => { const p = getPrestige(); return p ? p.getEvoRapidMult() : 1.0; };
      const pQueueMult    = () => { const p = getPrestige(); return p ? p.getQueueMult() : 1; };

      const RESOURCES = {
        rna:     { id: 'rna',     name: 'RNA',    sub: '基础遗传', color: '#0f766e', stroke: '#0d9488', bar: 'bg-teal-600',   baseCap: 60 },
        dna:     { id: 'dna',     name: 'DNA',    sub: '稳定基因', color: '#b45309', stroke: '#d97706', bar: 'bg-amber-600',  baseCap: 35 },
        protein: { id: 'protein', name: '蛋白质', sub: '身体材料', color: '#c2410c', stroke: '#ea580c', bar: 'bg-orange-600', baseCap: 40 },
        atp:     { id: 'atp',     name: 'ATP',    sub: '细胞能量', color: '#a16207', stroke: '#ca8a04', bar: 'bg-yellow-600', baseCap: 55 },
        biomass: { id: 'biomass', name: '生物质', sub: '血肉组织', color: '#3f6212', stroke: '#65a30d', bar: 'bg-lime-700',   baseCap: 60 }
      };

      function getResourceSub(resId, evo) {
        const base = RESOURCES[resId] ? RESOURCES[resId].sub : '';
        if (!evo || evo.rank < 4) return base;
        if (resId === 'biomass') {
          if (evo.kingdom === 'plant') return '枝叶组织';
          if (evo.kingdom === 'fungi') return '菌丝实体';
          return '血肉组织';
        }
        if (resId === 'atp') {
          if (evo.kingdom === 'plant') return '光合能量';
          if (evo.kingdom === 'fungi') return '代谢能量';
          return '身体能量';
        }
        if (resId === 'protein') {
          if (evo.kingdom === 'plant') return '植物蛋白';
          if (evo.kingdom === 'fungi') return '分解酶蛋白';
          return '身体材料';
        }
        return base;
      }

      /* =====================================================================
       * 3-TIER MULTI-REALM STRUCTURES（分阶段身体构造）
       * Tier 1: 单细胞构造（cell）
       * Tier 2: 多细胞早期躯体（animal_early / plant_early / fungi_early），从 0 起步
       * Tier 3: 进阶躯体（animal_land / animal_sea / plant_adv / fungi_adv），从 0 起步
       * 前代已建构造自动固化为「底层基础」，其产出、上限、基因点与防卫等级永久保留。
       * ===================================================================== */
      const STRUCTURE_REALM_TITLES = {
        cell:         { title: '细胞构造',     hint: '点击升级，打造单细胞基础' },
        animal_early: { title: '多细胞早期躯体', hint: '进入多细胞时代！旧细胞构造已固化，从头搭建动物躯体' },
        plant_early:  { title: '藻植早期构造',  hint: '进入多细胞藻植时代！旧细胞构造已固化，从头生长植物组织' },
        fungi_early:  { title: '菌丝网络构造',  hint: '进入菌丝时代！旧细胞构造已固化，从头织就分解菌网' },
        animal_land:  { title: '陆地进阶躯体',  hint: '踏上陆地新纪元！前代结构已固化，从头塑造陆生体格' },
        animal_sea:   { title: '海洋进阶躯体',  hint: '称霸海洋新纪元！前代结构已固化，从头强化水栖机能' },
        plant_adv:    { title: '进阶植物构造',  hint: '步入高阶植物时代！前代组织已固化，打造维管与感知网' },
        fungi_adv:    { title: '进阶真菌构造',  hint: '步入林下真菌时代！前代菌丝已固化，筑起巨型分解网' }
      };

      const STRUCTURES = [
        // -------------------- Tier 1 · 细胞构造 --------------------
        {
          id: 'membrane', eraTier: 1, realm: 'cell',
          name: '细胞膜', short: '膜', tag: '上限',
          unlockHint: '初始可用',
          desc: '把细胞包起来，能装更多遗传物质。',
          baseCost: { rna: 14 }, scale: 1.26,
          caps: { rna: 50, dna: 28 },
          effectDesc: 'RNA 上限 +50 · DNA 上限 +28',
          unlocked: () => true
        },
        {
          id: 'organelle', eraTier: 1, realm: 'cell',
          name: '细胞器', short: '细胞器', tag: '产出',
          unlockHint: '需：细胞膜 1 级 或 研究「形成细胞」',
          desc: '在海水里自动吸收养分，持续产出 RNA。',
          baseCost: { rna: 22, dna: 5 }, scale: 1.27,
          rates: { rna: 1.25 },
          effectDesc: 'RNA +1.25 / 秒',
          unlocked: (s) => (s.structures.membrane || 0) >= 1 || !!s.techs.lipid_vesicle
        },
        {
          id: 'ribosome', eraTier: 1, realm: 'cell',
          name: '核糖体', short: '核糖体', tag: '蛋白',
          unlockHint: '需研究：「合成蛋白质」',
          desc: '组装蛋白质的小车间，每个还给 1 个基因点。',
          baseCost: { rna: 54, dna: 16 }, scale: 1.28,
          rates: { protein: 0.85 }, caps: { protein: 34 }, genePts: 1,
          effectDesc: '蛋白质 +0.85 / 秒 · 蛋白上限 +34 · 基因点 +1',
          unlocked: (s) => !!s.techs.rna_translation
        },
        {
          id: 'nucleus', eraTier: 1, realm: 'cell',
          name: '细胞核', short: '细胞核', tag: '基因',
          unlockHint: '需研究：「DNA 复制」与「合成蛋白质」',
          desc: '专门保存并复制 DNA，每个也给 1 个基因点。',
          baseCost: { rna: 78, dna: 25, protein: 20 }, scale: 1.29,
          rates: { dna: 1.05 }, caps: { dna: 42 }, genePts: 1,
          effectDesc: 'DNA +1.05 / 秒 · 上限 +42 · 基因点 +1',
          unlocked: (s) => !!s.techs.nucleic_replication && !!s.techs.rna_translation
        },
        {
          id: 'lysosome', eraTier: 1, realm: 'cell',
          name: '溶酶体', short: '溶酶体', tag: '杀毒',
          unlockHint: '需研究：「免疫防御」',
          desc: '自动消灭来偷资源的病毒，拆解成额外 RNA 和 DNA。',
          baseCost: { dna: 46, protein: 36 }, scale: 1.32,
          defenseLv: 1, lootPct: 0.12,
          effectDesc: '自动杀病毒 · 掉落奖励 +12%/级',
          unlocked: (s) => !!s.techs.innate_immunity
        },
        {
          id: 'flagellum', eraTier: 1, realm: 'cell',
          name: '鞭毛', short: '鞭毛', tag: '游动',
          unlockHint: '需研究：「摆尾游动」',
          desc: '长出尾巴主动找吃的，加快所有产出与点击采集。',
          baseCost: { dna: 56, protein: 44 }, scale: 1.32,
          globalPct: 0.04, clickPct: 0.14,
          effectDesc: '总产出 +4% · 点击采集 +14%',
          unlocked: (s) => !!s.techs.motility
        },
        {
          id: 'mitochondria', eraTier: 1, realm: 'cell',
          name: '线粒体', short: '线粒体', tag: '供能',
          unlockHint: '需研究：「有氧呼吸」',
          desc: '细胞的发电厂，用氧气高效生产 ATP 能量。',
          baseCost: { dna: 80, protein: 66 }, scale: 1.30,
          rates: { atp: 1.55 }, caps: { atp: 58 },
          effectDesc: 'ATP +1.55 / 秒 · ATP 上限 +58',
          unlocked: (s) => !!s.techs.aerobic_respiration
        },

        // -------------------- Tier 2 · 多细胞动物早期躯体 --------------------
        {
          id: 'ani_body', eraTier: 2, realm: 'animal_early',
          name: '体壁与肌纤维', short: '肌纤维', tag: '体型',
          unlockHint: '进入多细胞动物解锁',
          desc: '细胞排成结实的体壁与肌纤维，开始长出真正的动物躯体。',
          baseCost: { dna: 120, protein: 95, atp: 65 }, scale: 1.28,
          rates: { biomass: 1.05 }, caps: { protein: 55, biomass: 60 },
          effectDesc: '生物质 +1.05/秒 · 蛋白上限 +55 · 生物质上限 +60',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },
        {
          id: 'ani_gut', eraTier: 2, realm: 'animal_early',
          name: '消化腔', short: '消化腔', tag: '消化',
          unlockHint: '进入多细胞动物解锁',
          desc: '体内围出专门消化食物的空腔，吸收养分比单细胞快得多。',
          baseCost: { dna: 125, protein: 100 }, scale: 1.28,
          rates: { rna: 1.8, protein: 1.15 }, caps: { rna: 70 },
          effectDesc: 'RNA +1.8/秒 · 蛋白 +1.15/秒 · RNA 上限 +70',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },
        {
          id: 'ani_gill', eraTier: 2, realm: 'animal_early',
          name: '鳃与循环', short: '鳃循环', tag: '供能',
          unlockHint: '进入多细胞动物解锁',
          desc: '体表长出换气鳃丝与体液循环，把海水氧气送进每层组织。',
          baseCost: { dna: 135, protein: 105, biomass: 45 }, scale: 1.29,
          rates: { atp: 1.65 }, caps: { atp: 75 },
          effectDesc: 'ATP +1.65/秒 · ATP 上限 +75',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },
        {
          id: 'ani_fin', eraTier: 2, realm: 'animal_early',
          name: '鳍足与运动', short: '鳍足', tag: '游动',
          unlockHint: '进入多细胞动物解锁',
          desc: '长出划水的鳍叶与附肢主动追食，全面取代单细胞鞭毛。',
          baseCost: { dna: 150, protein: 120, atp: 90 }, scale: 1.31,
          globalPct: 0.04, clickPct: 0.15,
          effectDesc: '总产出 +4% · 点击采集 +15%',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },
        {
          id: 'ani_defense', eraTier: 2, realm: 'animal_early',
          name: '棘刺与自卫器官', short: '棘刺', tag: '捕猎防卫',
          unlockHint: '进入多细胞动物解锁',
          desc: '体表长出护体棘刺与毒囊，自动反击海生天敌并协助追捕猎物。',
          baseCost: { protein: 135, atp: 105, biomass: 55 }, scale: 1.32,
          defenseLv: 1, lootPct: 0.12,
          effectDesc: '自动防卫捕猎 · 掉落奖励 +12%/级',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },
        {
          id: 'ani_ganglion', eraTier: 2, realm: 'animal_early',
          name: '原始神经节', short: '神经节', tag: '神经',
          unlockHint: '进入多细胞动物解锁',
          desc: '神经细胞聚成团块，感知水流与猎物动向，统筹躯体发育。',
          baseCost: { dna: 140, atp: 130, biomass: 90 }, scale: 1.33,
          rates: { dna: 1.15 }, caps: { dna: 65 }, genePts: 1, globalPct: 0.05,
          effectDesc: 'DNA +1.15/秒 · DNA 上限 +65 · 基因点 +1 · 总产出 +5%',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'animal'
        },

        // -------------------- Tier 2 · 多细胞藻植早期构造 --------------------
        {
          id: 'plt_wall', eraTier: 2, realm: 'plant_early',
          name: '纤维素细胞壁', short: '细胞壁', tag: '上限',
          unlockHint: '进入多细胞藻类解锁',
          desc: '给植物细胞套上坚韧纤维素外墙，稳步扩充全资源储量。',
          baseCost: { dna: 115, protein: 95, atp: 65 }, scale: 1.29,
          capAllPct: 0.04, caps: { biomass: 55 },
          effectDesc: '全资源上限 +4% · 生物质上限 +55',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'plant'
        },
        {
          id: 'plt_plastid', eraTier: 2, realm: 'plant_early',
          name: '密布叶绿体层', short: '叶绿体层', tag: '光合',
          unlockHint: '进入多细胞藻类解锁',
          desc: '把叶片面向阳光摊开，源源不断把阳光化成能量与遗传原料。',
          baseCost: { dna: 125, protein: 100 }, scale: 1.28,
          rates: { rna: 1.9, atp: 1.6 }, caps: { atp: 60 },
          effectDesc: 'RNA +1.9/秒 · ATP +1.6/秒 · ATP 上限 +60',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'plant'
        },
        {
          id: 'plt_holdfast', eraTier: 2, realm: 'plant_early',
          name: '固着器与根须', short: '固着根', tag: '扎根',
          unlockHint: '进入多细胞藻类解锁',
          desc: '紧紧抓住岩石与湿泥吸收矿质，提高蛋白合成与手动采集。',
          baseCost: { dna: 135, atp: 95 }, scale: 1.29,
          rates: { protein: 1.15 }, clickPct: 0.15, caps: { protein: 55 },
          effectDesc: '蛋白 +1.15/秒 · 点击采集 +15% · 蛋白上限 +55',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'plant'
        },
        {
          id: 'plt_toxin', eraTier: 2, realm: 'plant_early',
          name: '苦碱与棘刺', short: '苦碱刺', tag: '防啃抗虫',
          unlockHint: '进入多细胞藻类解锁',
          desc: '叶片里存满苦味物质和细刺，自动赶走啃食海胆与害虫。',
          baseCost: { protein: 135, atp: 105, biomass: 50 }, scale: 1.32,
          defenseLv: 1, lootPct: 0.12,
          effectDesc: '自动防啃抗虫 · 掉落/吸收 +12%/级',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'plant'
        },
        {
          id: 'plt_meristem', eraTier: 2, realm: 'plant_early',
          name: '分生组织', short: '分生组织', tag: '生长',
          unlockHint: '进入多细胞藻类解锁',
          desc: '茎尖与叶基不断分裂出新细胞，持续长出嫩枝与稳定基因。',
          baseCost: { dna: 140, protein: 115, atp: 100 }, scale: 1.31,
          rates: { biomass: 1.05, dna: 1.1 }, caps: { dna: 65 }, genePts: 1,
          effectDesc: '生物质 +1.05/秒 · DNA +1.1/秒 · DNA 上限 +65 · 基因点 +1',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'plant'
        },

        // -------------------- Tier 2 · 真菌菌丝网络构造 --------------------
        {
          id: 'fng_chitin', eraTier: 2, realm: 'fungi_early',
          name: '几丁质菌壁', short: '几丁质壁', tag: '护壁',
          unlockHint: '进入菌丝阶段解锁',
          desc: '厚实耐酸的几丁质外壳，扩大全资源容量并抵御外来菌群窃取。',
          baseCost: { dna: 115, protein: 95, atp: 65 }, scale: 1.29,
          capAllPct: 0.04, caps: { biomass: 50, protein: 45 }, drainMult: 0.85,
          effectDesc: '全上限 +4% · 生物质 +50 / 蛋白 +45 · 天敌偷取 -15%',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'fungi'
        },
        {
          id: 'fng_enzyme', eraTier: 2, realm: 'fungi_early',
          name: '胞外分解酶', short: '分解酶', tag: '分解',
          unlockHint: '进入菌丝阶段解锁',
          desc: '往泥土与倒木分泌强力消化酶，分解枯木残骸收获增加。',
          baseCost: { dna: 125, protein: 100 }, scale: 1.28,
          rates: { rna: 1.9, protein: 1.2 }, decompLootPct: 0.14,
          effectDesc: 'RNA +1.9/秒 · 蛋白 +1.2/秒 · 枯木分解 +14%/级',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'fungi'
        },
        {
          id: 'fng_hypha', eraTier: 2, realm: 'fungi_early',
          name: '蔓延菌丝束', short: '菌丝束', tag: '蔓延',
          unlockHint: '进入菌丝阶段解锁',
          desc: '成束的菌丝往四面八方钻进湿土，加快全部产出与手动分解。',
          baseCost: { dna: 135, protein: 110, atp: 85 }, scale: 1.31,
          rates: { biomass: 1.05 }, globalPct: 0.04, clickPct: 0.15,
          effectDesc: '生物质 +1.05/秒 · 总产出 +4% · 点击 +15%',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'fungi'
        },
        {
          id: 'fng_antibio', eraTier: 2, realm: 'fungi_early',
          name: '抗菌素腺', short: '抗菌腺', tag: '抗菌防卫',
          unlockHint: '进入菌丝阶段解锁',
          desc: '自动分泌抗菌素驱逐竞争霉菌与食菌虫，并回收额外养分。',
          baseCost: { protein: 135, atp: 105, biomass: 55 }, scale: 1.32,
          defenseLv: 1, lootPct: 0.12,
          effectDesc: '自动抗菌驱虫 · 奖励 +12%/级',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'fungi'
        },
        {
          id: 'fng_spore', eraTier: 2, realm: 'fungi_early',
          name: '孢子基因库', short: '孢子库', tag: '孢子',
          unlockHint: '进入菌丝阶段解锁',
          desc: '把适应环境的基因打包成无数孢子，提供基因点与充沛能量。',
          baseCost: { dna: 140, protein: 115, biomass: 70 }, scale: 1.32,
          rates: { dna: 1.15, atp: 1.55 }, caps: { dna: 65, atp: 65 }, genePts: 1,
          effectDesc: 'DNA +1.15/秒 · ATP +1.55/秒 · DNA/ATP 上限 +65 · 基因点 +1',
          unlocked: (s) => evoFlagIn(s, 'multicell') && getKingdom(s) === 'fungi'
        },

        // -------------------- Tier 3 · 陆地动物进阶躯体 --------------------
        {
          id: 'land_skeleton', eraTier: 3, realm: 'animal_land',
          name: '骨骼 / 几丁质外甲', short: '骨骼甲', tag: '体格',
          unlockHint: '动物登陆后解锁',
          desc: '撑起摆脱浮力后的沉重躯体，让陆地生命长得更大更结实。',
          baseCost: { protein: 195, atp: 155, biomass: 110 }, scale: 1.32,
          rates: { biomass: 1.25 }, caps: { protein: 105, biomass: 110 },
          effectDesc: '生物质 +1.25/秒 · 蛋白上限 +105 · 生物质上限 +110',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_land'
        },
        {
          id: 'land_lung', eraTier: 3, realm: 'animal_land',
          name: '肺与气管系统', short: '肺气管', tag: '呼吸',
          unlockHint: '动物登陆后解锁',
          desc: '直接呼吸富含氧气的陆地空气，爆发远超水中的高能代谢。',
          baseCost: { dna: 185, protein: 210, biomass: 150 }, scale: 1.32,
          rates: { atp: 1.75 }, caps: { atp: 120 },
          effectDesc: 'ATP +1.75/秒 · ATP 上限 +120',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_land'
        },
        {
          id: 'land_limb', eraTier: 3, realm: 'animal_land',
          name: '强健四肢 / 翅翼', short: '四肢', tag: '行动',
          unlockHint: '动物登陆后解锁',
          desc: '奔跑、攀爬或振翅翱翔，大范围觅食提升全部产出。',
          baseCost: { dna: 260, atp: 280, biomass: 230 }, scale: 1.34,
          globalPct: 0.04, clickPct: 0.18, rates: { rna: 2.0 },
          effectDesc: '总产出 +4% · 点击 +18% · RNA +2.0/秒',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_land'
        },
        {
          id: 'land_hunt', eraTier: 3, realm: 'animal_land',
          name: '利爪与感官捕猎', short: '利爪', tag: '捕猎防卫',
          unlockHint: '动物登陆后解锁',
          desc: '敏锐嗅觉视力配合尖牙利爪，自动协助狩猎并威慑陆地天敌。',
          baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
          defenseLv: 1, lootPct: 0.15, rates: { protein: 1.35 },
          effectDesc: '自动捕猎防卫 +1 · 掉落 +15%/级 · 蛋白 +1.35/秒',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_land'
        },
        {
          id: 'land_cortex', eraTier: 3, realm: 'animal_land',
          name: '大脑皮层与协作', short: '大脑', tag: '智慧',
          unlockHint: '动物登陆后解锁',
          desc: '发达的大脑皮层带来记忆、学习与群体配合，直指智慧觉醒。',
          baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
          rates: { dna: 1.35 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.05,
          effectDesc: 'DNA +1.35/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +5%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_land'
        },

        // -------------------- Tier 3 · 海洋动物进阶躯体 --------------------
        {
          id: 'sea_heart', eraTier: 3, realm: 'animal_sea',
          name: '高压循环系统', short: '高压循环', tag: '供能',
          unlockHint: '海洋动物进阶后解锁',
          desc: '强力心脏与闭管循环，在深水高压下依然保持澎湃动力。',
          baseCost: { dna: 185, protein: 210, biomass: 140 }, scale: 1.32,
          rates: { atp: 1.85 }, caps: { atp: 120, rna: 110 },
          effectDesc: 'ATP +1.85/秒 · ATP 上限 +120 · RNA 上限 +110',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_sea'
        },
        {
          id: 'sea_mantle', eraTier: 3, realm: 'animal_sea',
          name: '喷水推进 / 尾鳍', short: '尾鳍', tag: '游速',
          unlockHint: '海洋动物进阶后解锁',
          desc: '像箭一样在礁海与远洋穿梭，提升觅食速度与总产出。',
          baseCost: { dna: 260, atp: 280, biomass: 230 }, scale: 1.34,
          globalPct: 0.04, clickPct: 0.18, rates: { rna: 2.0 },
          effectDesc: '总产出 +4% · 点击 +18% · RNA +2.0/秒',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_sea'
        },
        {
          id: 'sea_tentacle', eraTier: 3, realm: 'animal_sea',
          name: '灵巧腕足 / 螯钳', short: '腕足', tag: '捕猎',
          unlockHint: '海洋动物进阶后解锁',
          desc: '既能精准撬开贝壳与捕鱼，又能搬石头修筑海底石穴。',
          baseCost: { protein: 185, atp: 150 }, scale: 1.32,
          rates: { protein: 1.3, biomass: 1.2 }, caps: { protein: 105, biomass: 110 }, lootPct: 0.15,
          effectDesc: '蛋白 +1.3/秒 · 生物质 +1.2/秒 · 蛋白/生物质上限 +105/+110 · 掉落 +15%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_sea'
        },
        {
          id: 'sea_sonar', eraTier: 3, realm: 'animal_sea',
          name: '变色发光 / 感知网', short: '感知网', tag: '智识防卫',
          unlockHint: '海洋动物进阶后解锁',
          desc: '靠发光、声呐与皮肤变色交流预警，自动索敌反击并催生海洋智慧。',
          baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
          rates: { dna: 1.3 }, caps: { dna: 125 }, genePts: 2, defenseLv: 1, globalPct: 0.05,
          effectDesc: 'DNA +1.3/秒 · DNA 上限 +125 · 基因点 +2 · 自动反击 +1 · 总产出 +5%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'animal_sea'
        },

        // -------------------- Tier 3 · 进阶植物构造 --------------------
        {
          id: 'plt_vascular', eraTier: 3, realm: 'plant_adv',
          name: '维管输导束', short: '维管束', tag: '输导',
          unlockHint: '植物进阶后解锁',
          desc: '纵贯根茎叶的高速输水与养分管道，撑起庞大的植物躯体。',
          baseCost: { dna: 180, protein: 185, atp: 145 }, scale: 1.32,
          rates: { atp: 2.1, protein: 1.6 }, capAllPct: 0.04, caps: { atp: 90, protein: 90 },
          effectDesc: 'ATP +2.1/秒 · 蛋白 +1.6/秒 · 全上限 +4% · ATP/蛋白上限 +90',
          unlocked: (s) => getActiveStructureTier(s).realm === 'plant_adv'
        },
        {
          id: 'plt_canopy', eraTier: 3, realm: 'plant_adv',
          name: '冠层枝叶', short: '冠层', tag: '光合',
          unlockHint: '植物进阶后解锁',
          desc: '高高舒展的枝叶冠层抢占整片阳光，持续堆积茂密枝叶。',
          baseCost: { dna: 215, atp: 225, biomass: 140 }, scale: 1.33,
          rates: { rna: 2.3, biomass: 1.65 }, caps: { biomass: 110 }, clickPct: 0.18,
          effectDesc: 'RNA +2.3/秒 · 生物质 +1.65/秒 · 生物质上限 +110 · 点击 +18%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'plant_adv'
        },
        {
          id: 'plt_defense', eraTier: 3, realm: 'plant_adv',
          name: '树皮硬甲 / 防虫毒腺', short: '护甲', tag: '防啃抗虫',
          unlockHint: '植物进阶后解锁',
          desc: '厚实木质树皮配防虫树脂，自动驱赶啃叶虫群并协助吸收肥力。',
          baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
          defenseLv: 1, lootPct: 0.15,
          effectDesc: '自动防啃/捕虫 +1 · 奖励 +15%/级',
          unlocked: (s) => getActiveStructureTier(s).realm === 'plant_adv'
        },
        {
          id: 'plt_network', eraTier: 3, realm: 'plant_adv',
          name: '根际共生与电信号网', short: '电信号网', tag: '感知',
          unlockHint: '植物进阶后解锁',
          desc: '根系在地底彼此相连，以化学与动作电位传讯，孕育植物智慧。',
          baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
          rates: { dna: 1.65 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.06,
          effectDesc: 'DNA +1.65/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +6%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'plant_adv'
        },

        // -------------------- Tier 3 · 进阶真菌构造 --------------------
        {
          id: 'fng_digester', eraTier: 3, realm: 'fungi_adv',
          name: '强效木质素分解', short: '木质分解', tag: '分解',
          unlockHint: '真菌进阶后解锁',
          desc: '分泌罕见的木质素分解酶，连最硬的古树倒木也能彻底化成养分。',
          baseCost: { dna: 180, protein: 185 }, scale: 1.32,
          rates: { rna: 2.0, protein: 1.4, atp: 1.7 }, caps: { atp: 115 }, decompLootPct: 0.18,
          effectDesc: 'RNA +2.0 · 蛋白 +1.4 · ATP +1.7/秒 · ATP 上限 +115 · 枯木分解 +18%/级',
          unlocked: (s) => getActiveStructureTier(s).realm === 'fungi_adv'
        },
        {
          id: 'fng_fruiting', eraTier: 3, realm: 'fungi_adv',
          name: '子实体群', short: '子实体', tag: '体型',
          unlockHint: '真菌进阶后解锁',
          desc: '雨后成片涌出的巨型菌盖与子实体群，快速扩充菌体储量。',
          baseCost: { dna: 185, protein: 195, atp: 160 }, scale: 1.33,
          rates: { biomass: 1.45 }, caps: { biomass: 110, protein: 105 },
          effectDesc: '生物质 +1.45/秒 · 生物质上限 +110 · 蛋白上限 +105',
          unlocked: (s) => getActiveStructureTier(s).realm === 'fungi_adv'
        },
        {
          id: 'fng_shield', eraTier: 3, realm: 'fungi_adv',
          name: '化学护域', short: '化学护域', tag: '抗菌防卫',
          unlockHint: '真菌进阶后解锁',
          desc: '在整片领地布下精准抗菌化学屏障，自动压制竞争霉菌与食菌虫。',
          baseCost: { protein: 270, atp: 270, biomass: 220 }, scale: 1.34,
          defenseLv: 1, lootPct: 0.15,
          effectDesc: '自动抗菌驱虫 +1 · 奖励 +15%/级',
          unlocked: (s) => getActiveStructureTier(s).realm === 'fungi_adv'
        },
        {
          id: 'fng_woodwide', eraTier: 3, realm: 'fungi_adv',
          name: '地下通信菌网', short: '地下菌网', tag: '菌网',
          unlockHint: '真菌进阶后解锁',
          desc: '连接整座森林的地下菌丝互联网，靠脉冲传递养分与林地信息。',
          baseCost: { dna: 195, atp: 320, biomass: 270 }, scale: 1.35,
          rates: { dna: 1.55 }, caps: { dna: 125 }, genePts: 2, globalPct: 0.06,
          effectDesc: 'DNA +1.55/秒 · DNA 上限 +125 · 基因点 +2 · 总产出 +6%',
          unlocked: (s) => getActiveStructureTier(s).realm === 'fungi_adv'
        }
      ];

      const STRUCT_BY_ID = {};
      STRUCTURES.forEach((d) => { STRUCT_BY_ID[d.id] = d; });

      function isFlytrapRoute(s = state, evo = null) {
        if (s && s.techs && (s.techs.plant_carnivorous || s.techs.leaf_dionaean)) return true;
        return !!(evo && evo.speciesId === 'dionaean');
      }

      // 当前所处的构造大阶（1 = 单细胞 / 2 = 多细胞早期 / 3 = 陆地或海洋/高阶专精）
      function getActiveStructureTier(s = state, evoArg = null) {
        if (!evoFlagIn(s, 'multicell')) {
          return { tier: 1, realm: 'cell', ...STRUCTURE_REALM_TITLES.cell };
        }
        const k = getKingdom(s) || (evoArg && evoArg.kingdom) || 'animal';
        const t = (s && s.techs) || {};
        if (k === 'plant') {
          if (t.plant_vascular || t.kelp_forest) {
            return { tier: 3, realm: 'plant_adv', ...STRUCTURE_REALM_TITLES.plant_adv };
          }
          return { tier: 2, realm: 'plant_early', ...STRUCTURE_REALM_TITLES.plant_early };
        }
        if (k === 'fungi') {
          if (t.fungi_prototaxites || t.fungi_woodrot || t.lichen_rock || t.lichen_extreme) {
            return { tier: 3, realm: 'fungi_adv', ...STRUCTURE_REALM_TITLES.fungi_adv };
          }
          return { tier: 2, realm: 'fungi_early', ...STRUCTURE_REALM_TITLES.fungi_early };
        }
        // Animal kingdom: sea specialist (cephalopod / crustacean / return-to-sea cetacean) vs land specialist
        if (t.mam_cetacean || t.mol_cephalopod || t.arth_sea || t.crust_armor || t.crust_tide) {
          return { tier: 3, realm: 'animal_sea', ...STRUCTURE_REALM_TITLES.animal_sea };
        }
        if (t.tetrapod_land || t.arth_land || (evoArg && evoArg.habitat === 'land')) {
          return { tier: 3, realm: 'animal_land', ...STRUCTURE_REALM_TITLES.animal_land };
        }
        return { tier: 2, realm: 'animal_early', ...STRUCTURE_REALM_TITLES.animal_early };
      }

      // 针对细分物种路线微调极少数 Tier 3 结构展示名（如捕蝇草「捕虫夹阵」、仙人掌「厚皮储水茎」、地衣「共生叶状体」）
      function getStructureDisplay(def, evo = null, opts = null) {
        if (!def) return { name: '', short: '', tag: '', desc: '', effectDesc: '' };
        const effDesc = (def.id === 'organelle' && def.rates && def.rates.rna && pEvoRapidMult() > 1)
          ? `RNA +${(def.rates.rna * pEvoRapidMult()).toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1')} / 秒`
          : def.effectDesc;
        if (opts && opts.forceCell) {
          return { name: def.name, short: def.short || def.name, tag: def.tag, desc: def.desc, effectDesc: effDesc };
        }
        const s = state;
        const t = (s && s.techs) || {};
        if (def.id === 'plt_canopy') {
          if (isFlytrapRoute(s, evo)) {
            return {
              name: '捕虫夹阵', short: '捕虫夹', tag: '捕虫',
              desc: '灵敏带齿的捕虫夹连成一片，既晒太阳又能随时合拢捕虫补肥。',
              effectDesc: effDesc
            };
          }
          if (t.plant_succulent || (evo && evo.speciesId === 'cactoid')) {
            return {
              name: '厚皮储水茎', short: '储水茎', tag: '储水',
              desc: '肥厚多汁的绿色肉质茎，锁住每一滴雨水并持续光合生长。',
              effectDesc: effDesc
            };
          }
          if (t.plant_kelp || (evo && evo.speciesId === 'laminarian')) {
            return {
              name: '巨藻浮叶冠', short: '浮叶冠', tag: '光合',
              desc: '由气囊托到海面的绵长巨藻叶片，把整片海域的阳光收入囊中。',
              effectDesc: effDesc
            };
          }
        }
        if (def.id === 'plt_defense') {
          if (isFlytrapRoute(s, evo)) {
            return {
              name: '捕虫毒腺与诱捕', short: '捕虫腺', tag: '捕虫防啃',
              desc: '散发蜜香诱捕路过飞虫，并分泌酸液消化养分、驱赶害虫。',
              effectDesc: effDesc
            };
          }
          if (t.plant_succulent || (evo && evo.speciesId === 'cactoid')) {
            return {
              name: '荒漠刺甲', short: '刺甲', tag: '防啃抗虫',
              desc: '浑身密布坚硬尖刺，自动挡住啃食害虫并保护宝贵水分。',
              effectDesc: effDesc
            };
          }
        }
        if (def.id === 'fng_fruiting' && (t.fungi_lichen || (evo && evo.speciesId === 'lichenoid'))) {
          return {
            name: '共生叶状体', short: '叶状体', tag: '共生',
            desc: '真菌与绿藻紧密交织的耐旱叶状体，贴着岩石也能稳稳扩张。',
            effectDesc: effDesc
          };
        }
        return { name: def.name, short: def.short || def.name, tag: def.tag, desc: def.desc, effectDesc: effDesc };
      }

      /* =====================================================================
       * EVOLUTION TREE（数据驱动）· 进化路线的唯一数据来源
       * ---------------------------------------------------------------------
       * state.techs[id] === true  表示这个节点已经走过（里程碑和分岔选项都存这里）。
       *
       * EVO_GROUPS：互斥分岔组。组里选了一个，其它选项永久锁死（不可回头）。
       * EVO_NODES ：所有节点。字段说明：
       *   id          唯一 id
       *   name, desc  卡片标题 / 一句话说明（简单口语中文）
       *   kind        'tech' = 里程碑（进化树、里程碑卡片）；'fork' = 某个分岔组里的一个选项
       *   group       分岔组 id（EVO_GROUPS），只有 fork 才有；也可以写成 exclusiveGroup（同义）
       *   route       所在路线：'cell' | 'animal' | 'plant' | 'fungi'（展示 / 过滤用）
       *   kingdom     只在这个界里出现：null | 'animal' | 'plant' | 'fungi'
       *   setsKingdom （界分叉的选项）选了它就进入哪个界
       *   tier        在路线上的深度；已走节点里 tier 最大、带 stage 的那个 = 当前形态
       *   parent      进化树画图用的主父节点（真正的门槛看 prereqs）
       *   prereqs     必须全部走过
       *   prereqAny   至少走过其中一个（可选）
       *   cost        花费
       *   effects     数值效果，见 EFFECT_RULES（乘法 / 加法 / 开关）
       *   onTake      (state) => {} 走过时执行一次的特殊逻辑（数值效果优先用 effects，这个只给不好写成数据的事）
       *   effectDesc  效果的文字说明
       *   pros, cons  分岔卡片上的长处 / 短处
       *   unlockRes   走过后解锁的资源
       *   flags       能力标记（hasEvoFlag 查询），例如 'multicell'
       *   stage       到达的身体阶段（STAGE_RANK），修饰性节点不填
       *   formLabel   画面左上角的生物名字
       *   labelMods   { 阶段: 名字 } 在某些阶段改写生物名字（印记、界分叉用）
       *   stageLabel  顶栏阶段徽章
       *   cellTitle   细胞内部视图的标题
       *   heroForm    主角形象：IMG_POOL 里的精灵 key（如 hero_alga），或程序化形态
       *               'rna' | 'cell' | 'volvox' | 'pikaia' | 'medusa' | 'tiktaalik'
       *   heroFallback 精灵缺图时用的程序化形态
       *   habitat     主角站在哪：'water' | 'land'（对应地图布局 heroSpots）
       *   heroDesc    鼠标指向主角时的说明
       *   scene       场景地图 key（SCENE_MAPS），走过后场景切过去
       *   ageMa       这一步发生的年代（百万年前）。走过后时钟跳到这里；
       *               时钟自然流逝也不会越过「下一个可走节点」的 ageMa
       *   crisis      走过后触发的危机（CRISES）
       *   finale      走过后可以选定物种（诞生智慧）
       *   takeLog     走过时额外写的一条里程碑日志（可选）
       *   isLeaf, species  最后一个分叉：决定结局物种（P1 填）
       *   goalHint    这是下一步目标时，左侧「下一步」显示的提示
       *   x, y        当前进化树面板（760×205 SVG）里的位置
       * ===================================================================== */
      const EVO_GROUPS = {
        imprint1: { id: 'imprint1', title: '印记 1 · 外膜软硬', hint: '研究「形成细胞」后开启', imprint: true },
        imprint2: { id: 'imprint2', title: '印记 2 · 早期吃法', hint: '研究「合成蛋白质」后开启', imprint: true },
        kingdom:  { id: 'kingdom',  title: '大分岔 · 走哪条生命之路', hint: '研究「真核细胞」后开启', big: true },
        // ---- 动物 ----
        body_plan:      { id: 'body_plan',      kingdom: 'animal', title: '动物分岔 · 身体蓝图', hint: '研究「多细胞动物」后开启', big: true },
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
        // ---- 植物 ----
        plant_way:      { id: 'plant_way',      kingdom: 'plant', title: '植物分岔 · 留海还是登陆', hint: '研究「多细胞藻类」后开启', big: true },
        plant_form:     { id: 'plant_form',     kingdom: 'plant', title: '维管植物 · 长成什么样' },
        // ---- 真菌 ----
        fungi_way:      { id: 'fungi_way',      kingdom: 'fungi', title: '真菌分岔 · 找谁过日子', hint: '研究「菌丝」后开启', big: true },
        fungi_form:     { id: 'fungi_form',     kingdom: 'fungi', title: '真菌 · 地下还是地上' }
      };

      const EVO_NODES = [
        // ---------- 细胞时代（所有路线共用） ----------
        {
          id: 'lipid_vesicle', kind: 'tech', route: 'cell', tier: 1, parent: null,
          name: '形成细胞',
          prereqs: [], cost: { rna: 22 },
          desc: '形成完整的细胞外壳。解锁「细胞器」和第 1 个进化印记，手动点 RNA +1。',
          effects: { click_rna_base: 2 },
          stage: 'protocell', formLabel: '原初脂质泡', stageLabel: '原初细胞', cellTitle: '原始脂质泡',
          heroForm: 'cell', scene: 'map_ep1_hadean', ageMa: 3900,
          goalHint: '攒 22 RNA 研究「形成细胞」',
          x: 58, y: 102
        },
        {
          id: 'rna_translation', kind: 'tech', route: 'cell', tier: 2, parent: 'lipid_vesicle',
          name: '合成蛋白质',
          prereqs: ['lipid_vesicle'], cost: { rna: 70, dna: 18 },
          desc: '学会制造蛋白质。解锁「核糖体」、海底「晶洞」、基因加点和第 2 个进化印记。',
          unlockRes: ['protein'],
          stage: 'prokaryote', formLabel: '原核古菌', stageLabel: '原核细胞', cellTitle: '原核细胞',
          heroForm: 'cell', scene: 'map_ep2_archean', ageMa: 3700,
          goalHint: '点叠层石换 DNA，研究「合成蛋白质」',
          x: 172, y: 52
        },
        {
          id: 'nucleic_replication', kind: 'tech', route: 'cell', tier: 2, parent: 'lipid_vesicle',
          name: 'DNA 复制',
          prereqs: ['lipid_vesicle'], cost: { rna: 88, dna: 26 },
          desc: '基因更稳定。手动合成 DNA 消耗减半、产出 +50%，可造「细胞核」。',
          effects: { dna_click_cost: 0.6, dna_click_gain: 1.5 },
          stage: 'prokaryote', formLabel: '原核古菌', stageLabel: '稳定基因', cellTitle: '原核细胞',
          heroForm: 'cell', scene: 'map_ep2_archean', ageMa: 3700,
          goalHint: '攒 DNA 研究「DNA 复制」',
          x: 172, y: 152
        },
        {
          id: 'innate_immunity', kind: 'tech', route: 'cell', tier: 3, parent: 'rna_translation',
          name: '免疫防御',
          prereqs: ['rna_translation'], cost: { rna: 135, dna: 45, protein: 32 },
          desc: '能认出入侵的病毒。解锁「溶酶体」自动杀毒。',
          ageMa: 3400,
          goalHint: '点出「免疫防御」，好自动杀病毒',
          x: 295, y: 52
        },
        {
          id: 'motility', kind: 'tech', route: 'cell', tier: 3, parent: 'nucleic_replication',
          name: '摆尾游动',
          prereqs: ['rna_translation', 'nucleic_replication'], cost: { rna: 145, dna: 52, protein: 30 },
          desc: '长出鞭毛在海里游动觅食。解锁「鞭毛」。',
          ageMa: 3300,
          goalHint: '点出「摆尾游动」，长出鞭毛',
          x: 295, y: 152
        },
        {
          id: 'eukaryote', kind: 'tech', route: 'cell', tier: 4, parent: 'innate_immunity',
          name: '真核细胞',
          prereqs: ['innate_immunity', 'motility'], cost: { rna: 230, dna: 95, protein: 68 },
          desc: '内部结构升级，所有资源上限 +30%，开启「走哪条生命之路」大分岔（会引来氧气危机）。',
          effects: { cap_all: 1.3 },
          stage: 'eukaryote', formLabel: '真核大细胞', stageLabel: '真核细胞', cellTitle: '真核细胞',
          heroForm: 'cell', scene: 'map_ep3_proterozoic', ageMa: 2450,
          crisis: 'oxidation',
          goalHint: '点出免疫与游动，升级「真核细胞」',
          x: 418, y: 102
        },
        {
          id: 'aerobic_respiration', kind: 'tech', route: 'cell', tier: 5, parent: 'eukaryote',
          name: '有氧呼吸',
          prereqs: ['eukaryote'], cost: { dna: 145, protein: 105 },
          desc: '把有毒氧气变成动力。解锁「ATP」和「线粒体」，可解决氧气危机。',
          unlockRes: ['atp'],
          stageLabel: '有氧呼吸', ageMa: 2300,
          goalHint: '研究「有氧呼吸」，用氧气造 ATP',
          x: 535, y: 54
        },

        // ---------- 印记 1：外膜软硬（原核阶段） ----------
        {
          id: 'fluid_membrane', kind: 'fork', group: 'imprint1', route: 'cell', tier: 1,
          name: '柔软薄皮',
          prereqs: ['lipid_vesicle'], cost: { dna: 15 },
          desc: '表皮薄，吸收海水养分更快。',
          effects: { rate_rna: 1.14, rate_protein: 1.14 },
          effectDesc: 'RNA 与蛋白质自动产出 +14%',
          pros: '吸收快：RNA、蛋白质产出 +14%', cons: '皮薄：病毒照样偷',
          labelMods: { protocell: '柔膜囊泡' }
        },
        {
          id: 'silicate_wall', kind: 'fork', group: 'imprint1', route: 'cell', tier: 1,
          name: '坚硬外壳',
          prereqs: ['lipid_vesicle'], cost: { dna: 15 },
          desc: '体表长出硬壳骨刺，耐撞防毒。',
          effects: { cap_all: 1.15, drain: 0.5 },
          effectDesc: '全资源上限 +15%，病毒偷取减半',
          pros: '能装：上限 +15%，病毒偷得少', cons: '壳厚：产出没有加成',
          labelMods: { protocell: '硅壳囊泡', prokaryote: '硅甲原核菌' }
        },

        // ---------- 印记 2：早期吃法（原核阶段） ----------
        {
          id: 'chemosynthesis', kind: 'fork', group: 'imprint2', route: 'cell', tier: 2,
          name: '化能合成',
          prereqs: ['rna_translation'], cost: { dna: 45, protein: 20 },
          desc: '靠海底热泉里的化学物质过活，没阳光也不受影响。',
          effects: { rate_atp: 1.1, rate_rna: 1.1, snow_immune: true },
          effectDesc: '不怕冰封减产，ATP 与 RNA +10%',
          pros: '靠热泉：不怕冰封，ATP、RNA +10%', cons: '守着热泉：点击没有加成',
          labelMods: { eukaryote: '化能真核细胞' }
        },
        {
          id: 'heterotrophy', kind: 'fork', group: 'imprint2', route: 'cell', tier: 2,
          name: '异养吞食',
          prereqs: ['rna_translation'], cost: { dna: 45, protein: 20 },
          desc: '吃海里现成的有机物，主动出击，抢资源快。',
          effects: { loot: 1.3, click: 1.25 },
          effectDesc: '抓营养泡和杀病毒奖励 +30%，点击 +25%',
          pros: '会抢食：拾取奖励 +30%，点击 +25%', cons: '靠吃别人：冰封时照样减产',
          labelMods: { eukaryote: '捕食真核细胞' }
        },

        // ---------- 大分岔：走哪条生命之路（真核之后） ----------
        {
          id: 'kingdom_animal', kind: 'fork', group: 'kingdom', route: 'animal', tier: 5, setsKingdom: 'animal',
          name: '动物 · 吞噬作用',
          prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
          desc: '把别的细胞整个吞下去。以后会动、会捕食。',
          effects: { click: 1.2, loot: 1.2, rate_rna: 0.94 },
          effectDesc: '点击 +20%，营养泡和病毒奖励 +20%；RNA 产出 -6%',
          pros: '会动会抓：点击、拾取 +20%', cons: '得一直找吃的：RNA 产出 -6%',
          labelMods: { eukaryote: '吞噬真核细胞' }, ageMa: 1800
        },
        {
          id: 'kingdom_plant', kind: 'fork', group: 'kingdom', route: 'plant', tier: 5, setsKingdom: 'plant',
          name: '植物 · 叶绿体',
          prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
          desc: '把蓝藻收进细胞里当叶绿体，晒太阳就有能量，但不会动。',
          effects: { rate_atp: 1.14, rate_rna: 1.08, click: 0.85 },
          effectDesc: 'ATP +14%、RNA +8%；点击采集 -15%',
          pros: '晒太阳就有能量：ATP +14%、RNA +8%', cons: '不会动：点击采集 -15%',
          labelMods: { eukaryote: '带叶绿体的细胞' }, ageMa: 1800
        },
        {
          id: 'kingdom_fungi', kind: 'fork', group: 'kingdom', route: 'fungi', tier: 5, setsKingdom: 'fungi',
          name: '真菌 · 几丁质',
          prereqs: ['eukaryote'], cost: { dna: 120, protein: 80 },
          desc: '长出几丁质细胞壁，什么都能分解，以后用菌丝连成网。',
          effects: { cap_all: 1.1, loot: 1.25, rate_atp: 0.92 },
          effectDesc: '资源上限 +10%，病毒和营养泡奖励 +25%；ATP -8%',
          pros: '分解万物：上限 +10%，拾取 +25%', cons: '不能晒太阳：ATP -8%',
          labelMods: { eukaryote: '几丁质细胞' }, ageMa: 1800
        },

        // ---------- 动物路线（多细胞之后：软体 / 节肢 / 脊索三条身体蓝图，设计规格 §2.2） ----------
        // 多细胞之后的节点：花费由 mix 自动算（见下面的 autoCostNodes），route / kingdom / habitat / 主角形象没写就跟着前一步
        {
          id: 'multicellular', kind: 'tech', route: 'animal', kingdom: 'animal', tier: 6, parent: 'aerobic_respiration',
          name: '多细胞动物', short: '多细胞',
          prereqs: ['aerobic_respiration', 'kingdom_animal'], cost: { dna: 185, protein: 135, atp: 85 },
          desc: '告别单细胞！解锁「生物质」和海边「浅滩」，接下来要选身体蓝图。',
          unlockRes: ['biomass'], flags: ['multicell'],
          stage: 'multicell', formLabel: '多细胞团簇', stageLabel: '多细胞动物', cellTitle: '多细胞生物的一个细胞',
          heroForm: 'hero_sponge', heroFallback: 'volvox', scene: 'map_ep4_cambrian', ageMa: 750,
          crisis: 'snowball',
          goalHint: '造线粒体攒 ATP，升级「多细胞动物」'
        },
        // 身体蓝图
        {
          id: 'bp_mollusc', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
          name: '软体动物', short: '软体',
          desc: '身子软软的，背上长一层壳，在海底慢慢爬。以后能长成章鱼、乌贼。',
          effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '有壳护身', con: '爬得慢',
          stage: 'mollusc', formLabel: '早期软体动物', stageLabel: '软体动物',
          heroForm: 'hero_mollusc', heroFallback: ['nautiloid', 'medusa'], scene: 'map_ep4_cambrian', ageMa: 530,
          heroDesc: '一只背着小壳的软体动物，正用肉足在海底慢慢爬。'
        },
        {
          id: 'bp_arthropod', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
          name: '节肢动物', short: '节肢',
          desc: '身上长出一节一节的硬甲和腿。以后能长成螃蟹、昆虫、蜘蛛。',
          effects: { rate_protein: 1.14, scale: 0.97, rate_rna: 0.94 }, pro: '硬甲分节', con: '甲壳费料',
          stage: 'arthropod', formLabel: '早期节肢动物', stageLabel: '节肢动物',
          heroForm: 'hero_arthropod_sea', heroFallback: ['trilobite', 'pikaia'], scene: 'map_ep4_cambrian', ageMa: 530,
          heroDesc: '一身分节的硬甲，很多条小腿在海底飞快地划。'
        },
        {
          id: 'bp_chordate', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
          name: '脊索动物', short: '脊索',
          desc: '背上长出一根软软的脊索，游得又快又稳。以后能长成鱼、青蛙、恐龙和人。',
          effects: { rate_biomass: 1.16, queue: 2, cap_all: 0.96 }, pro: '流线身体', con: '没有护甲',
          stage: 'chordate', formLabel: '早期脊索动物', stageLabel: '脊索动物',
          heroForm: 'pikaia', scene: 'map_ep4_cambrian', ageMa: 530,
          heroDesc: '细长的身子里有一根脊索，左右一摆就游出去老远。'
        },

        // ---- 软体 → 头足类 → 章鱼族 / 乌贼族 ----
        {
          id: 'mol_shell', prereqs: ['bp_mollusc'], mix: 'pa',
          name: '浮力外壳', short: '浮力壳',
          desc: '壳里隔出一间间气室，能像潜水艇一样上浮下沉。',
          effects: { rate_atp: 1.12 },
          stage: 'nautiloid', formLabel: '长壳鹦鹉螺', stageLabel: '鹦鹉螺',
          heroForm: 'nautiloid', heroFallback: 'medusa', scene: 'map_ord_cephalopod_reef', ageMa: 485
        },
        {
          id: 'mol_cephalopod', prereqs: ['mol_shell'], mix: 'pab',
          name: '头足类 · 甩掉外壳', short: '头足类',
          desc: '不再背着重壳，靠喷水飞快游动，腕足越来越灵活。',
          effects: { click: 1.2, rate_biomass: 1.1 },
          stage: 'cephalopod', formLabel: '早期头足类', stageLabel: '头足类',
          heroForm: 'hero_cephalopod', heroFallback: ['octigoran', 'medusa'], ageMa: 445,
          crisis: 'ord_ice'
        },
        {
          id: 'mol_brain', prereqs: ['mol_cephalopod'], mix: 'dab',
          name: '大脑与腕足', short: '大脑',
          desc: '大脑变大，每条腕足都长出自己的「小脑子」，能分头干活。',
          effects: { rate_dna: 1.14, queue: 1 },
          stage: 'cephalopod_brain', formLabel: '聪明的头足类', stageLabel: '会思考的腕足', ageMa: 410
        },
        {
          id: 'mol_skin', prereqs: ['mol_brain'], mix: 'dpb',
          name: '变色皮肤', short: '变色皮',
          desc: '皮肤里长出色素小囊，一眨眼就能变颜色，躲敌人、吓对手都用它。',
          effects: { loot: 1.18, drain: 0.75 },
          stage: 'cephalopod_skin', formLabel: '变色头足类', stageLabel: '变色伪装',
          scene: 'map_ocean_den', ageMa: 372, crisis: 'anoxia'
        },
        {
          id: 'leaf_octigoran', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'octigoran',
          name: '独居 · 八腕巧手', short: '章鱼族',
          desc: '一个人住在石洞里，八条腕足各干各的活，手巧得惊人。',
          effects: { queue: 1, click: 1.15, loot: 0.9 }, pro: '八腕巧手', con: '不爱合群',
          ageMa: 300, heroForm: 'octigoran', heroFallback: ['medusa']
        },
        {
          id: 'leaf_teuthid', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'teuthid',
          name: '群居 · 发光交流', short: '乌贼族',
          desc: '成群结队地游，身上一闪一闪地发光，用光来说话。',
          effects: { global: 1.05, rate_rna: 1.1, click: 0.9 }, pro: '发光交流', con: '身子太软',
          ageMa: 300, heroForm: 'teuthid', heroFallback: ['octigoran', 'medusa']
        },

        // ---- 节肢 → 留海（蟹族） | 登陆 → 昆虫（蚁族 / 螳螂族） / 蛛形（蛛族） ----
        {
          id: 'arth_sea', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pa',
          name: '留在海里 · 甲壳类', short: '甲壳类',
          desc: '留在海里，把外壳长得更厚更硬。以后能长成螃蟹。',
          effects: { cap_all: 1.1, drain: 0.7, click: 0.9 }, pro: '甲厚安全', con: '笨重',
          stage: 'crustacean', formLabel: '早期甲壳动物', stageLabel: '甲壳类',
          heroForm: 'hero_arthropod_sea', heroFallback: ['trilobite'], scene: 'map_ord_cephalopod_reef', ageMa: 485
        },
        {
          id: 'arth_land', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pab',
          name: '登陆 · 气管呼吸', short: '登陆',
          desc: '身上长出细细的气管直接吸空气，爬上潮湿的岸边。以后能长成昆虫或蜘蛛。',
          effects: { rate_biomass: 1.14, rate_atp: 1.08, cap_all: 0.94 }, pro: '陆上没对手', con: '怕晒干',
          stage: 'arthropod_land', formLabel: '登陆节肢动物', stageLabel: '节肢登陆',
          heroForm: 'hero_insect_early', heroFallback: ['trilobite'], habitat: 'land', scene: 'map_sil_tidal', ageMa: 430
        },
        {
          id: 'crust_armor', prereqs: ['arth_sea'], mix: 'pb',
          name: '钙化硬壳', short: '钙壳',
          desc: '从海水里吸收钙，把甲壳长得像石头一样硬。',
          effects: { rate_protein: 1.12 },
          stage: 'crustacean_armor', formLabel: '硬壳甲壳动物', stageLabel: '钙化硬壳',
          ageMa: 445, crisis: 'ord_ice'
        },
        {
          id: 'crust_tide', prereqs: ['crust_armor'], mix: 'dpb',
          name: '潮汐筑巢', short: '筑巢',
          desc: '学会在潮水边搬石头筑巢，涨潮躲进去，退潮出来找吃的。',
          effects: { rate_dna: 1.12, cap_all: 1.06 },
          stage: 'crustacean_den', formLabel: '筑巢甲壳动物', stageLabel: '潮汐筑巢',
          scene: 'map_sil_tidal', ageMa: 372, crisis: 'anoxia'
        },
        {
          id: 'leaf_carcinid', prereqs: ['crust_tide'], mix: 'dpab', isLeaf: true, species: 'carcinid',
          name: '蟹族 · 大钳与石巢', short: '蟹族',
          desc: '身子缩成扁圆，两只大钳又能干活又能打架，住进了海边的石巢。',
          effects: { cap_all: 1.06, loot: 1.12 },
          ageMa: 300, scene: 'map_ocean_den', heroForm: 'carcinid', heroFallback: ['trilobite']
        },
        {
          id: 'arth_insect', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
          name: '六条腿 · 昆虫', short: '昆虫',
          desc: '身体分成头、胸、腹三段，六条腿跑得飞快，生得也快。',
          effects: { rate_biomass: 1.12, scale: 0.97, cap_all: 0.94 }, pro: '生得快', con: '个头小',
          stage: 'insect', formLabel: '早期昆虫', stageLabel: '昆虫', ageMa: 400
        },
        {
          id: 'arth_arachnid', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
          name: '八条腿 · 蛛形类', short: '蛛形类',
          desc: '八条长腿加一对毒牙，躲在暗处等猎物上门。',
          effects: { loot: 1.25, click: 1.12, rate_biomass: 0.92 }, pro: '会伏击', con: '生得慢',
          stage: 'arachnid', formLabel: '早期蛛形动物', stageLabel: '蛛形类',
          heroForm: 'hero_arachnid_early', heroFallback: ['mantis', 'trilobite'], ageMa: 400
        },
        {
          id: 'insect_wings', prereqs: ['arth_insect'], mix: 'pa',
          name: '长出翅膀', short: '翅膀',
          desc: '背上长出两对薄翅，成了地球上第一批会飞的动物。',
          effects: { rate_atp: 1.14, click: 1.12 },
          stage: 'insect_wing', formLabel: '有翅昆虫', stageLabel: '会飞的昆虫',
          heroFallback: ['mantis', 'trilobite'], scene: 'map_carb_swamp', ageMa: 320
        },
        {
          id: 'insect_meta', prereqs: ['insect_wings'], mix: 'dab',
          name: '完全变态', short: '变态',
          desc: '小时候是虫子，长大变成另一副模样，大小不抢同一口饭。',
          effects: { rate_biomass: 1.14 },
          stage: 'insect_meta', formLabel: '变态昆虫', stageLabel: '完全变态',
          scene: 'map_perm_basin', ageMa: 252, crisis: 'permian'
        },
        {
          id: 'leaf_antid', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'antid',
          name: '群居 · 分工蚁巢', short: '蚁族',
          desc: '成千上万只住在一个巢里，有的挖洞、有的找吃的、有的看家。',
          effects: { global: 1.06, scale: 0.96, click: 0.9 }, pro: '分工合作', con: '个个都一样',
          ageMa: 120, scene: 'map_meso_forest', heroForm: 'antid', heroFallback: ['trilobite']
        },
        {
          id: 'leaf_mantis', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'mantis',
          name: '独居 · 镰刀猎手', short: '螳螂族',
          desc: '前腿长成两把镰刀，一个人埋伏，一下就抓住猎物。',
          effects: { click: 1.2, loot: 1.18, global: 0.96 }, pro: '快刀猎手', con: '不爱合群',
          ageMa: 120, scene: 'map_meso_forest', heroForm: 'mantis', heroFallback: ['trilobite']
        },
        {
          id: 'spider_silk', prereqs: ['arth_arachnid'], mix: 'pa',
          name: '吐丝', short: '吐丝',
          desc: '肚子末端能吐出又细又韧的丝，拿来包卵、拉绳、搭窝。',
          effects: { cap_all: 1.08 },
          stage: 'arachnid_silk', formLabel: '吐丝蛛形动物', stageLabel: '吐丝',
          scene: 'map_carb_swamp', ageMa: 380
        },
        {
          id: 'spider_web', prereqs: ['spider_silk'], mix: 'dab',
          name: '织网', short: '织网',
          desc: '把丝织成一张大网挂在路口，飞虫撞上来就跑不掉。',
          effects: { loot: 1.18, rate_dna: 1.1 },
          stage: 'arachnid_web', formLabel: '织网蜘蛛', stageLabel: '织网',
          scene: 'map_perm_basin', ageMa: 252, crisis: 'permian'
        },
        {
          id: 'leaf_arachnid', prereqs: ['spider_web'], mix: 'dpab', isLeaf: true, species: 'arachnid',
          name: '蛛族 · 丝线巧手', short: '蛛族',
          desc: '用丝编绳、织网、搭桥，耐心和手艺都是一流。',
          effects: { loot: 1.12, click: 1.1 },
          ageMa: 180, scene: 'map_meso_forest', heroForm: 'arachnid', heroFallback: ['mantis', 'trilobite']
        },

        // ---- 脊索 → 有颌鱼 → 肉鳍鱼 → 登陆 → 两栖 | 羊膜卵 ----
        {
          id: 'jawed_fish', prereqs: ['bp_chordate'], mix: 'dp',
          name: '有颌鱼 · 长出下巴', short: '有颌鱼',
          desc: '长出能开合的下巴，什么都能咬得动，成了海里的大鱼。',
          effects: { click: 1.15, rate_protein: 1.1 },
          stage: 'fish', formLabel: '早期有颌鱼', stageLabel: '有颌鱼',
          heroForm: 'hero_fish_jawed', heroFallback: ['tangfish', 'pikaia'], scene: 'map_ord_cephalopod_reef', ageMa: 443,
          crisis: 'ord_ice'
        },
        {
          id: 'lobe_fin', prereqs: ['jawed_fish'], mix: 'pab',
          name: '肉鳍鱼 · 鳍里长骨头', short: '肉鳍鱼',
          desc: '鱼鳍里长出一节节骨头，能撑着身子在浅水底爬。',
          effects: { rate_biomass: 1.12, rate_dna: 1.1 },
          stage: 'lobe_fish', formLabel: '肉鳍鱼', stageLabel: '肉鳍鱼',
          heroForm: 'tiktaalik', heroFallback: ['pikaia'], scene: 'map_ep5_devonian', ageMa: 400
        },
        {
          id: 'tetrapod_land', prereqs: ['lobe_fin'], mix: 'dab',
          name: '登陆 · 提塔利克', short: '登陆',
          desc: '长出脖子和四条小短腿，第一次把头伸出水面呼吸空气。',
          effects: { rate_atp: 1.08, cap_all: 1.06 },
          stage: 'tetrapod', formLabel: '早期四足鱼', stageLabel: '四足鱼登陆', cellTitle: '四足鱼的身体细胞',
          heroForm: 'hero_tiktaalik', heroFallback: ['tiktaalik', 'pikaia'], ageMa: 370, crisis: 'anoxia',
          heroDesc: '长出了鱼鳍、外鳃和四条小短腿，离爬上陆地只有一步之遥。'
        },
        {
          id: 'tet_amphibian', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'pab',
          name: '水里产卵 · 两栖类', short: '两栖',
          desc: '小时候在水里，长大爬上岸，皮肤湿湿的也能呼吸。',
          effects: { rate_rna: 1.12, rate_biomass: 1.1, cap_all: 0.94 }, pro: '水陆都能住', con: '离不开水边',
          stage: 'amphibian', formLabel: '早期两栖动物', stageLabel: '两栖类',
          heroForm: 'hero_amphibian', heroFallback: ['chlorosalamander', 'tiktaalik'], habitat: 'land', scene: 'map_carb_swamp', ageMa: 340
        },
        {
          id: 'tet_amniote', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'dab',
          name: '带壳的蛋 · 羊膜卵', short: '羊膜卵',
          desc: '蛋外面包一层壳，在干地上也能孵出小宝宝，再也不用回水里。',
          effects: { cap_all: 1.1, rate_atp: 1.06, rate_protein: 0.93 }, pro: '彻底离开水', con: '生蛋费料',
          stage: 'amniote', formLabel: '早期羊膜动物', stageLabel: '羊膜动物',
          heroForm: 'hero_reptile_early', heroFallback: ['gecko', 'tiktaalik'], habitat: 'land', scene: 'map_carb_swamp', ageMa: 312
        },
        {
          id: 'amph_skin', prereqs: ['tet_amphibian'], mix: 'pa',
          name: '会呼吸的皮肤', short: '湿皮',
          desc: '湿润的皮肤直接吸氧气，躲在水边泥里也能过日子。',
          effects: { rate_atp: 1.08 },
          stage: 'amphibian_skin', formLabel: '湿皮两栖动物', stageLabel: '湿皮呼吸', ageMa: 300
        },
        {
          id: 'amph_algae', prereqs: ['amph_skin'], mix: 'dab',
          name: '皮里住进绿藻', short: '共生藻',
          desc: '让绿藻住进半透明的皮肤里，晒晒太阳就能分到吃的。',
          effects: { rate_rna: 1.12, rate_biomass: 1.08 },
          stage: 'amphibian_algae', formLabel: '绿皮两栖动物', stageLabel: '藻类共生',
          heroForm: 'chlorosalamander', heroFallback: ['tiktaalik'], ageMa: 252, crisis: 'permian'
        },
        {
          id: 'leaf_chlorosalamander', prereqs: ['amph_algae'], mix: 'dpab', isLeaf: true, species: 'chlorosalamander',
          name: '绿螈族 · 晒太阳回血', short: '绿螈族',
          desc: '绿皮肤晒太阳就顶饿，断了尾巴还能再长出来。',
          effects: { rate_atp: 1.08, cap_all: 1.06 },
          ageMa: 150, scene: 'map_meso_forest'
        },
        {
          id: 'am_synapsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dab',
          name: '合弓类 · 似哺乳爬行动物', short: '合弓类',
          desc: '牙齿分出门牙和大牙，身子开始保温，是哺乳动物的老祖宗。',
          effects: { rate_atp: 1.08, click: 1.08, rate_biomass: 0.93 }, pro: '身子暖和', con: '吃得多',
          stage: 'synapsid', formLabel: '合弓类', stageLabel: '合弓类',
          heroForm: 'hero_synapsid', heroFallback: ['gecko', 'lupine'], scene: 'map_perm_basin', ageMa: 300
        },
        {
          id: 'am_sauropsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dpb',
          name: '蜥形类 · 鳞片护身', short: '蜥形类',
          desc: '全身长满鳞片，不怕晒不怕干。以后能长成蜥蜴、乌龟、恐龙和鸟。',
          effects: { cap_all: 1.08, drain: 0.75, rate_biomass: 1.08, rate_atp: 0.93 }, pro: '鳞片耐旱', con: '冷血怕冷',
          stage: 'sauropsid', formLabel: '蜥形类', stageLabel: '蜥形类',
          heroForm: 'hero_reptile_early', heroFallback: ['gecko'], scene: 'map_perm_basin', ageMa: 300
        },

        // ---- 合弓类 → 哺乳 → 灵长 / 食肉 / 回归海洋 ----
        {
          id: 'mammal', prereqs: ['am_synapsid'], mix: 'dpb',
          name: '哺乳动物 · 喂奶长毛', short: '哺乳',
          desc: '长出一身毛保暖，用奶水喂大孩子，躲在地洞里熬过大灭绝。',
          effects: { global: 1.06, rate_dna: 1.1 },
          stage: 'mammal', formLabel: '早期哺乳动物', stageLabel: '哺乳动物',
          heroForm: 'hero_mammal_early', heroFallback: ['felid', 'lupine'], scene: 'map_meso_forest', ageMa: 250,
          crisis: 'permian'
        },
        {
          id: 'mam_primate', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
          name: '上树 · 灵长类', short: '灵长',
          desc: '爬上大树，手指会抓握，两只眼睛朝前看得准。',
          effects: { rate_dna: 1.12, click: 1.08, rate_biomass: 0.93 }, pro: '手巧脑大', con: '长得慢',
          stage: 'primate', formLabel: '早期灵长类', stageLabel: '灵长类',
          heroForm: 'hero_primate', heroFallback: ['homo_sapiens'], scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'mam_carnivora', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
          name: '打猎 · 食肉类', short: '食肉',
          desc: '长出尖牙利爪和灵敏的鼻子，靠打猎过日子。',
          effects: { click: 1.18, loot: 1.18, rate_rna: 0.93 }, pro: '尖牙利爪', con: '饿得快',
          stage: 'carnivore', formLabel: '早期食肉兽', stageLabel: '食肉类',
          heroForm: 'lupine', heroFallback: ['felid'], scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'mam_cetacean', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
          name: '回到大海 · 鲸豚类', short: '回归海洋',
          desc: '走回海里，前腿变成鳍，后腿慢慢消失，成了海里最大的动物。',
          effects: { cap_all: 1.1, rate_rna: 1.08, rate_protein: 0.93 }, pro: '大海很大', con: '上不了岸',
          stage: 'cetacean', formLabel: '早期鲸', stageLabel: '鲸豚类',
          heroForm: 'cetacean', heroFallback: ['tangfish'], habitat: 'water', scene: 'map_ceno_coast', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'leaf_homo_sapiens', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_sapiens',
          name: '走出草原 · 人类', short: '人类',
          desc: '站起来用两条腿走路，空出两只手做工具、生火。',
          effects: { global: 1.05, click: 0.92 }, pro: '什么都会一点', con: '没有尖牙利爪',
          ageMa: 0.3, heroForm: 'homo_sapiens'
        },
        {
          id: 'leaf_homo_borealis', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_borealis',
          name: '留在冰原 · 冰原人', short: '冰原人',
          desc: '在冰川边上住下，长得又矮又壮，一点也不怕冷。',
          effects: { cap_all: 1.08, snow_immune: true, rate_biomass: 0.93 }, pro: '不怕冷', con: '吃得多',
          ageMa: 0.4, heroForm: 'homo_borealis', heroFallback: ['homo_sapiens']
        },
        {
          id: 'leaf_lupine', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'lupine',
          name: '成群打猎 · 狼族', short: '狼族',
          desc: '一家子一起打猎，嚎叫一声全队都知道该往哪跑。',
          effects: { loot: 1.18, rate_rna: 0.95 }, pro: '群猎', con: '不爱种地',
          ageMa: 1.0, heroForm: 'lupine'
        },
        {
          id: 'leaf_felid', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'felid',
          name: '夜里伏击 · 猫族', short: '猫族',
          desc: '眼睛在夜里也看得清，一个人悄悄靠近，一扑就中。',
          effects: { click: 1.2, cap_all: 0.96 }, pro: '夜里眼尖', con: '不爱干重活',
          ageMa: 1.0, heroForm: 'felid'
        },
        {
          id: 'leaf_cetacean', prereqs: ['mam_cetacean'], mix: 'dpab', isLeaf: true, species: 'cetacean',
          name: '鲸豚族 · 远海歌者', short: '鲸豚族',
          desc: '脑子越来越大，用歌声隔着很远聊天，把大海当成家。',
          effects: { rate_rna: 1.08, global: 1.04 },
          ageMa: 5, scene: 'map_ceno_coast'
        },

        // ---- 蜥形类 → 爬行（壁虎族 / 陆龟族） / 恐龙 → 鸟（鸦族） / 翼龙（翼龙族） ----
        {
          id: 'sau_reptile', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dpb',
          name: '贴地生活 · 爬行类', short: '爬行',
          desc: '贴着地面过日子，省吃俭用，一顿能撑好多天。',
          effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '省吃俭用', con: '动作慢',
          stage: 'reptile', formLabel: '早期爬行动物', stageLabel: '爬行类',
          heroForm: 'gecko', heroFallback: ['tortoisan'], ageMa: 250, crisis: 'permian'
        },
        {
          id: 'sau_dinosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dab',
          name: '站起来跑 · 恐龙', short: '恐龙',
          desc: '腿长到身子正下方，站起来跑得飞快，成了陆地的霸主。',
          effects: { global: 1.07, rate_biomass: 1.1, rate_atp: 0.93 }, pro: '陆地霸主', con: '个头大吃得多',
          stage: 'dinosaur', formLabel: '早期恐龙', stageLabel: '恐龙',
          heroForm: 'hero_dinosaur', heroFallback: ['gecko'], scene: 'map_meso_forest', ageMa: 240, crisis: 'permian'
        },
        {
          id: 'sau_pterosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'pab',
          name: '张开皮翼 · 翼龙', short: '翼龙',
          desc: '长长的手指撑起一张皮翼，第一批会飞的脊椎动物。（小行星撞击时会更难熬）',
          effects: { rate_atp: 1.1, click: 1.12, cap_all: 0.94 }, pro: '会飞', con: '撞击时最难熬',
          stage: 'pterosaur', formLabel: '早期翼龙', stageLabel: '翼龙',
          heroForm: 'hero_pterosaur_early', heroFallback: ['pterosaur'], scene: 'map_meso_forest', ageMa: 228, crisis: 'permian'
        },
        {
          id: 'leaf_gecko', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'gecko',
          name: '爬墙变色 · 壁虎族', short: '壁虎族',
          desc: '脚掌能贴住峭壁，皮肤会变色，敌人很难找到。',
          effects: { drain: 0.8, click: 1.12 }, pro: '变色躲藏', con: '怕冷',
          ageMa: 40, scene: 'map_ceno_grassland', heroForm: 'gecko'
        },
        {
          id: 'leaf_tortoisan', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'tortoisan',
          name: '背上硬壳 · 陆龟族', short: '陆龟族',
          desc: '背着一座小房子过日子，慢是慢，但活得特别久。',
          effects: { cap_all: 1.1, global: 0.96 }, pro: '活得久', con: '慢性子',
          ageMa: 40, scene: 'map_ceno_grassland', heroForm: 'tortoisan'
        },
        {
          id: 'bird', prereqs: ['sau_dinosaur'], mix: 'dpab',
          name: '羽毛与翅膀 · 鸟类', short: '鸟类',
          desc: '小个子恐龙长出羽毛和翅膀，躲过了小行星，成了今天的鸟。',
          effects: { rate_atp: 1.12, click: 1.12 },
          stage: 'bird', formLabel: '早期鸟类', stageLabel: '鸟类',
          heroForm: 'corvid', heroFallback: ['pterosaur'], scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'leaf_corvid', prereqs: ['bird'], mix: 'dpab', isLeaf: true, species: 'corvid',
          name: '鸦族 · 巧嘴智禽', short: '鸦族',
          desc: '鸟里最聪明的一支，会用嘴编东西，还会藏余粮。',
          effects: { rate_dna: 1.1, cap_all: 1.06 },
          ageMa: 10, heroForm: 'corvid'
        },
        {
          id: 'ptero_glide', prereqs: ['sau_pterosaur'], mix: 'dpab',
          name: '中空骨与翼膜', short: '滑翔',
          desc: '骨头变空变轻，翼膜更大，能乘着海风滑翔一整天。',
          effects: { rate_atp: 1.12, global: 1.04 },
          stage: 'pterosaur_glide', formLabel: '滑翔翼龙', stageLabel: '乘风滑翔',
          heroForm: 'pterosaur', scene: 'map_ceno_coast', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'leaf_pterosaur', prereqs: ['ptero_glide'], mix: 'dpab', isLeaf: true, species: 'pterosaur',
          name: '翼龙族 · 跨海滑翔', short: '翼龙族',
          desc: '撞击后活下来的最后一支翼龙，张开皮翼飞越海峡和高山。',
          effects: { click: 1.12, rate_atp: 1.08 },
          ageMa: 20, scene: 'map_ceno_coast', heroForm: 'pterosaur'
        },

        // ---------- 植物路线（设计规格 §2.3） ----------
        {
          id: 'plant_multicell', kind: 'tech', route: 'plant', kingdom: 'plant', tier: 6, parent: 'aerobic_respiration',
          name: '多细胞藻类', short: '多细胞藻',
          prereqs: ['aerobic_respiration', 'kingdom_plant'], cost: { dna: 185, protein: 135, atp: 85 },
          desc: '很多藻细胞连成一片，一起晒太阳。解锁「生物质」和海边「浅滩」。',
          unlockRes: ['biomass'], flags: ['multicell'],
          stage: 'multicell', formLabel: '多细胞藻团', stageLabel: '多细胞藻类', cellTitle: '藻类的一个细胞',
          heroForm: 'hero_alga', heroFallback: 'volvox', scene: 'map_ep4_cambrian', ageMa: 750,
          crisis: 'snowball',
          goalHint: '造线粒体攒 ATP，升级「多细胞藻类」'
        },
        {
          id: 'plant_kelp', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pa', flags: ['neural'],
          name: '留在海里 · 巨藻', short: '巨藻',
          desc: '扎根在浅海石头上，叶子往上长，一直长到海面晒太阳。',
          effects: { rate_rna: 1.12, rate_atp: 1.08, cap_all: 0.94 }, pro: '不缺水', con: '浪大站不稳',
          stage: 'kelp', formLabel: '早期巨藻', stageLabel: '巨藻',
          heroForm: 'hero_alga', heroFallback: ['kelp'], habitat: 'water', sessile: true, scene: 'map_kelp_forest', ageMa: 480,
          heroDesc: '一丛巨藻扎根在海底石头上，叶片随着海浪轻轻摆动。'
        },
        {
          id: 'plant_moss', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pb', flags: ['neural'],
          name: '登陆 · 苔藓', short: '苔藓',
          desc: '长出不怕干的表皮，爬上潮湿的岩石，成了第一批陆地植物。',
          effects: { rate_biomass: 1.14, cap_all: 1.06, rate_rna: 0.93 }, pro: '陆地没人抢', con: '怕干',
          stage: 'land_plant', formLabel: '早期苔藓', stageLabel: '登陆苔藓', cellTitle: '苔藓的一个细胞',
          heroForm: 'hero_moss', heroFallback: ['moss'], habitat: 'land', sessile: true, scene: 'map_early_land', ageMa: 470,
          heroDesc: '一小片绿苔趴在岸边石头上，靠阳光和雨水慢慢长大。'
        },
        {
          id: 'kelp_float', prereqs: ['plant_kelp'], mix: 'pa',
          name: '气囊浮叶', short: '气囊',
          desc: '叶子根部鼓起小气囊，把叶片托到有阳光的水面。',
          effects: { cap_all: 1.08 },
          stage: 'kelp_float', formLabel: '浮叶巨藻', stageLabel: '气囊浮叶', ageMa: 445, crisis: 'ord_ice'
        },
        {
          id: 'kelp_forest', prereqs: ['kelp_float'], mix: 'pab',
          name: '海底森林', short: '海底林',
          desc: '一株挨一株连成整片海底森林，小鱼小虾都来这里安家。',
          effects: { rate_biomass: 1.14, rate_atp: 1.08 },
          stage: 'kelp_forest', formLabel: '巨藻林', stageLabel: '海底森林', ageMa: 372, crisis: 'anoxia'
        },
        {
          id: 'kelp_sense', prereqs: ['kelp_forest'], mix: 'dab',
          name: '潮汐感知', short: '感知',
          desc: '整片巨藻林能一起感觉到潮水和阳光的变化，提前做好准备。',
          effects: { rate_dna: 1.12, global: 1.04 },
          stage: 'kelp_sense', formLabel: '会感知的巨藻林', stageLabel: '潮汐感知', ageMa: 330
        },
        {
          id: 'leaf_laminarian', prereqs: ['kelp_sense'], mix: 'dpab', isLeaf: true, species: 'laminarian',
          name: '巨藻族 · 海底森林', short: '巨藻族',
          desc: '整片海带林像一个大家庭，随潮水一起摇，一起「想事情」。',
          effects: { cap_all: 1.06, rate_rna: 1.08 },
          ageMa: 300, heroForm: 'laminarian', heroFallback: ['hero_alga', 'kelp']
        },
        {
          id: 'plant_vascular', prereqs: ['plant_moss'], mix: 'pab',
          name: '维管植物 · 长出茎', short: '维管',
          desc: '身体里长出运水的细管，能把水从根送到顶，越长越高。',
          effects: { rate_biomass: 1.12, rate_rna: 1.1 },
          stage: 'vascular', formLabel: '早期蕨类', stageLabel: '维管植物',
          heroForm: 'hero_fern', heroFallback: ['fern'], scene: 'map_sil_tidal', ageMa: 400
        },
        {
          id: 'plant_tree', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dab',
          name: '长成大树', short: '大树',
          desc: '茎变成又粗又硬的树干，长得比谁都高，抢到最多的阳光。',
          effects: { cap_all: 1.12, scale: 1.04 }, pro: '又高又大', con: '长得慢',
          stage: 'tree', formLabel: '早期大树', stageLabel: '树木',
          heroForm: 'hero_tree_early', heroFallback: ['tree'], scene: 'map_carb_swamp', ageMa: 360
        },
        {
          id: 'plant_succulent', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dpb',
          name: '肉质储水 · 多肉', short: '多肉',
          desc: '叶子和茎变得又厚又多汁，把水存起来，去最干的地方过日子。',
          effects: { cap_all: 1.06, drain: 0.7, rate_biomass: 0.93 }, pro: '不怕旱', con: '长得慢',
          stage: 'succulent', formLabel: '早期多肉植物', stageLabel: '多肉植物',
          heroForm: 'cactus', scene: 'map_perm_basin', ageMa: 270
        },
        {
          id: 'plant_carnivorous', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'pab',
          name: '会抓虫 · 食虫植物', short: '食虫',
          desc: '叶子变成小陷阱，在贫瘠的泥地里靠抓虫子补充养料。',
          effects: { click: 1.2, loot: 1.18, cap_all: 0.94 }, pro: '会抓虫', con: '只能在湿地',
          stage: 'carnivorous_plant', formLabel: '早期食虫植物', stageLabel: '食虫植物',
          heroForm: 'flytrap', scene: 'map_meso_forest', ageMa: 90
        },
        {
          id: 'tree_roots', prereqs: ['plant_tree'], mix: 'dpb',
          name: '根系连网', short: '根网',
          desc: '地下的根和根连在一起，互相分水、分养料、传消息。',
          effects: { global: 1.05, rate_dna: 1.1 },
          stage: 'tree_roots', formLabel: '连根大树', stageLabel: '根系连网', ageMa: 300
        },
        {
          id: 'tree_heart', prereqs: ['tree_roots'], mix: 'dab',
          name: '坚硬心材', short: '心材',
          desc: '树干中心变得又硬又耐烂，大火和干旱都烧不死。',
          effects: { cap_all: 1.08 },
          stage: 'tree_heart', formLabel: '硬木大树', stageLabel: '坚硬心材', ageMa: 252, crisis: 'permian'
        },
        {
          id: 'leaf_arborean', prereqs: ['tree_heart'], mix: 'dpab', isLeaf: true, species: 'arborean',
          name: '巨木族 · 千年古木', short: '巨木族',
          desc: '一片根连根的大树林，长老能活上千年，记得很多事。',
          effects: { cap_all: 1.06, rate_dna: 1.08 },
          ageMa: 150, scene: 'map_meso_forest', heroForm: 'arborean', heroFallback: ['hero_tree_early', 'tree']
        },
        {
          id: 'succ_store', prereqs: ['plant_succulent'], mix: 'pab',
          name: '厚皮储水', short: '储水',
          desc: '外皮长出蜡层，一滴水也舍不得漏，熬过最热最干的年代。',
          effects: { cap_all: 1.08 },
          stage: 'succ_store', formLabel: '储水植物', stageLabel: '厚皮储水', ageMa: 252, crisis: 'permian'
        },
        {
          id: 'succ_spines', prereqs: ['succ_store'], mix: 'dab',
          name: '叶子变刺', short: '尖刺',
          desc: '叶子缩成一根根尖刺，又省水又能防着被啃。',
          effects: { drain: 0.75, loot: 1.15 },
          stage: 'succ_spines', formLabel: '带刺植物', stageLabel: '叶子变刺', ageMa: 120
        },
        {
          id: 'leaf_cactoid', prereqs: ['succ_spines'], mix: 'dpab', isLeaf: true, species: 'cactoid',
          name: '仙人掌族 · 荒漠储水', short: '仙人掌族',
          desc: '在最干的荒漠里扎下根，一场雨能撑好几个月。',
          effects: { drain: 0.82, cap_all: 1.06 },
          ageMa: 30, scene: 'map_perm_basin', heroForm: 'cactoid', heroFallback: ['cactus']
        },
        {
          id: 'carn_trap', prereqs: ['plant_carnivorous'], mix: 'pab',
          name: '夹子叶', short: '夹子叶',
          desc: '叶子长成两片带齿的夹子，虫子一碰就合上。',
          effects: { click: 1.15 },
          stage: 'carn_trap', formLabel: '夹子叶植物', stageLabel: '夹子叶', ageMa: 80
        },
        {
          id: 'carn_signal', prereqs: ['carn_trap'], mix: 'dab',
          name: '电信号', short: '电信号',
          desc: '叶子里传出像神经一样的电信号，反应快得像动物。',
          effects: { rate_dna: 1.12 },
          stage: 'carn_signal', formLabel: '会放电的食虫植物', stageLabel: '电信号',
          scene: 'map_ceno_grassland', ageMa: 66, crisis: 'impact'
        },
        {
          id: 'leaf_dionaean', prereqs: ['carn_signal'], mix: 'dpab', isLeaf: true, species: 'dionaean',
          name: '捕蝇草族 · 电闪捕手', short: '捕蝇草族',
          desc: '反应最快的植物，靠电信号指挥叶子，抓虫当肥料。',
          effects: { click: 1.12, loot: 1.12 },
          ageMa: 30, heroForm: 'dionaean', heroFallback: ['flytrap']
        },

        // ---------- 真菌路线（设计规格 §2.4） ----------
        {
          id: 'fungi_hyphae', kind: 'tech', route: 'fungi', kingdom: 'fungi', tier: 6, parent: 'aerobic_respiration',
          name: '菌丝', short: '菌丝',
          prereqs: ['aerobic_respiration', 'kingdom_fungi'], cost: { dna: 185, protein: 135, atp: 85 },
          desc: '细胞连成细长的菌丝，四处钻、四处分解。解锁「生物质」和海边「浅滩」。',
          unlockRes: ['biomass'], flags: ['multicell'],
          stage: 'multicell', formLabel: '菌丝团', stageLabel: '菌丝体', cellTitle: '菌丝的一个细胞',
          heroForm: 'hero_mycelium', heroFallback: 'volvox', scene: 'map_ep4_cambrian', ageMa: 750,
          crisis: 'snowball',
          goalHint: '造线粒体攒 ATP，升级「菌丝」'
        },
        {
          id: 'fungi_lichen', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pa', flags: ['neural'],
          name: '和藻类搭伙 · 地衣', short: '地衣',
          desc: '把绿藻包进菌丝里，一个出房子一个出饭，光秃秃的石头上也能活。',
          effects: { rate_atp: 1.12, cap_all: 1.06, snow_immune: true, rate_biomass: 0.9 }, pro: '什么苦都能吃', con: '长得极慢',
          stage: 'lichen', formLabel: '早期地衣', stageLabel: '地衣',
          heroForm: 'hero_lichen', heroFallback: ['lichen'], habitat: 'land', sessile: true, scene: 'map_early_land', ageMa: 480,
          heroDesc: '一片斑斑点点的地衣贴在石头上，绿藻和菌丝挤在一起过日子。'
        },
        {
          id: 'fungi_land', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pb', flags: ['neural'],
          name: '登陆 · 腐生', short: '腐生',
          desc: '跟着早期植物一起上岸，分解枯死的东西过活。',
          effects: { loot: 1.18, rate_biomass: 1.12, rate_atp: 0.93 }, pro: '到处有吃的', con: '得等别人先死',
          stage: 'land_fungi', formLabel: '早期真菌', stageLabel: '登陆真菌', cellTitle: '真菌的一个细胞',
          heroForm: 'hero_mycelium', heroFallback: ['mycelium'], habitat: 'land', sessile: true, scene: 'map_early_land', ageMa: 460,
          heroDesc: '菌丝在湿泥和枯藻里织成一张网，悄悄把它们分解掉。'
        },
        {
          id: 'lichen_rock', prereqs: ['fungi_lichen'], mix: 'pa',
          name: '溶石成土', short: '溶石',
          desc: '分泌酸水把石头一点点化开，变成第一层薄薄的土。',
          effects: { rate_protein: 1.14 },
          stage: 'lichen_rock', formLabel: '溶石地衣', stageLabel: '溶石成土', ageMa: 420
        },
        {
          id: 'lichen_extreme', prereqs: ['lichen_rock'], mix: 'pab',
          name: '极限求生', short: '极限',
          desc: '冻上几年、晒干几年，下一场雨又活过来。',
          effects: { cap_all: 1.1 },
          stage: 'lichen_extreme', formLabel: '耐苦地衣', stageLabel: '极限求生', ageMa: 252, crisis: 'permian'
        },
        {
          id: 'lichen_spread', prereqs: ['lichen_extreme'], mix: 'dab',
          name: '粉芽繁殖', short: '粉芽',
          desc: '身上掉下一粒粒带着藻的小粉团，风一吹就去别处安家。',
          effects: { global: 1.05 },
          stage: 'lichen_spread', formLabel: '满山地衣', stageLabel: '粉芽繁殖', ageMa: 120
        },
        {
          id: 'leaf_lichenoid', prereqs: ['lichen_spread'], mix: 'dpab', isLeaf: true, species: 'lichenoid',
          name: '地衣族 · 石上先锋', short: '地衣族',
          desc: '冰原、荒漠、高山顶上都有它们，是最能吃苦的一族。',
          effects: { cap_all: 1.06, rate_protein: 1.08 },
          ageMa: 40, scene: 'map_early_land', heroForm: 'lichenoid', heroFallback: ['hero_lichen', 'lichen']
        },
        {
          id: 'fungi_prototaxites', prereqs: ['fungi_land'], mix: 'pab',
          name: '原杉藻巨柱', short: '巨柱',
          desc: '长成好几米高的大柱子，是当时陆地上最高的生物。',
          effects: { cap_all: 1.08, rate_biomass: 1.08 },
          stage: 'prototaxites', formLabel: '原杉藻', stageLabel: '原杉藻巨柱',
          heroForm: 'hero_mushroom', heroFallback: ['mushroom'], ageMa: 420
        },
        {
          id: 'fungi_woodrot', prereqs: ['fungi_prototaxites'], mix: 'dab',
          name: '分解木头', short: '腐木',
          desc: '学会分解又硬又难啃的木头，满地倒下的大树都成了吃的。',
          effects: { loot: 1.18, rate_rna: 1.1 },
          stage: 'woodrot', formLabel: '腐木真菌', stageLabel: '分解木头',
          heroForm: 'hero_mycelium', heroFallback: ['mycelium'], scene: 'map_fungal_underworld', ageMa: 300
        },
        {
          id: 'fungi_net', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'dpb',
          name: '地下大网', short: '菌网',
          desc: '菌丝在地下连成好几里的大网，还跟树根搭伙交换养料。',
          effects: { cap_all: 1.1, global: 1.04, click: 0.9 }, pro: '全身相连', con: '见不得光',
          stage: 'fungi_net', formLabel: '地下菌网', stageLabel: '地下菌网',
          heroForm: 'hero_mycelium', heroFallback: ['mycelium'], ageMa: 250
        },
        {
          id: 'fungi_cap', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'pab',
          name: '冒出伞盖', short: '伞菌',
          desc: '在地面上撑起一把把伞，把孢子撒向四面八方。',
          effects: { rate_biomass: 1.14, loot: 1.15, cap_all: 0.94 }, pro: '扩张快', con: '伞盖不耐久',
          stage: 'mushroom', formLabel: '伞菌', stageLabel: '伞菌',
          heroForm: 'hero_mushroom', heroFallback: ['mushroom'], ageMa: 250
        },
        {
          id: 'net_dark', prereqs: ['fungi_net'], mix: 'dab',
          name: '撞击后的黑暗', short: '黑暗',
          desc: '小行星把天遮黑，植物大批死去，地下菌网吃得饱饱的。',
          effects: { rate_biomass: 1.1 },
          stage: 'fungi_net_dark', formLabel: '黑暗菌网', stageLabel: '撞击后的黑暗',
          ageMa: 66, crisis: 'impact'
        },
        {
          id: 'cap_dark', prereqs: ['fungi_cap'], mix: 'dab',
          name: '撞击后的黑暗', short: '黑暗',
          desc: '小行星把天遮黑，倒下的大树遍地都是，蘑菇长满了大地。',
          effects: { rate_biomass: 1.1 },
          stage: 'mushroom_dark', formLabel: '遍地蘑菇', stageLabel: '撞击后的黑暗',
          ageMa: 66, crisis: 'impact'
        },
        {
          id: 'leaf_mycelial', prereqs: ['net_dark'], mix: 'dpab', isLeaf: true, species: 'mycelial',
          name: '菌网族 · 地下大网', short: '菌网族',
          desc: '整片林子底下是一张会思考的大网，哪里有事马上都知道。',
          effects: { global: 1.04, cap_all: 1.06 },
          ageMa: 20, scene: 'map_fungal_underworld', heroForm: 'mycelial', heroFallback: ['hero_mycelium', 'mycelium']
        },
        {
          id: 'leaf_agaric', prereqs: ['cap_dark'], mix: 'dpab', isLeaf: true, species: 'agaric',
          name: '伞菌族 · 孢子云', short: '伞菌族',
          desc: '一夜之间冒出一大片蘑菇，风一吹孢子飘满天。',
          effects: { rate_biomass: 1.08, loot: 1.12 },
          ageMa: 20, scene: 'map_fungal_underworld', heroForm: 'agaric', heroFallback: ['hero_mushroom', 'mushroom']
        }
      ];

      // 数值效果的合并规则：mul = 连乘，add = 相加，max = 取最大，flag = 任意一个为真即生效
      const EFFECT_RULES = {
        rate_rna: 'mul', rate_dna: 'mul', rate_protein: 'mul', rate_atp: 'mul', rate_biomass: 'mul',
        cap_all: 'mul',          // 所有资源上限
        global: 'mul',           // 总产出倍率
        click: 'mul',            // 手动点击采集
        loot: 'mul',             // 营养泡 / 杀病毒奖励
        scale: 'mul',            // 建筑涨价幅度（<1 = 涨得慢）
        drain: 'mul',            // 病毒偷取比例
        dna_click_cost: 'mul',   // 手动合成 DNA 花的 RNA
        dna_click_gain: 'mul',   // 手动合成 DNA 的产出
        queue: 'add',            // 演化队列格数
        click_rna_base: 'max',   // 手动点 RNA 的基础值
        snow_immune: 'flag'      // 全球冰封不减产
      };

      // 旧版第 3 次分岔（左右对称 / 群体）已删除，效果留给后面的节点复用（P1 可以直接展开到节点 effects 里）
      const EFFECT_PRESETS = {
        bilateral: { rate_biomass: 1.30, queue: 2 },                  // 原「流线鱼形」
        colonial:  { scale: 0.90, global: 1.20, cap_all: 1.25 }       // 原「抱团群居」
      };

      const EVO_BY_ID = {};
      EVO_NODES.forEach((n) => {
        // exclusiveGroup 是 group 的别名（两种写法都认）
        if (n.exclusiveGroup && !n.group) n.group = n.exclusiveGroup;
        if (n.group) n.exclusiveGroup = n.group;
        if (!n.kind) n.kind = n.group ? 'fork' : 'tech';
        EVO_BY_ID[n.id] = n;
      });
      // 身体阶段的先后（越大越高级）；同一级可以有多种（多细胞之后的各路线形态都是 5，同级时 tier 大的算当前形态）
      const STAGE_RANK = { rna: 0, protocell: 1, prokaryote: 2, eukaryote: 3, multicell: 4, vertebrate: 5, land_plant: 5, land_fungi: 5, sapient: 5, species: 6 };

      /* ---- 效果说明自动生成：effectDesc / pros / cons 没手写时，按 effects 拼出来 ---- */
      const EFFECT_LABELS = {
        rate_rna: 'RNA 产出', rate_dna: 'DNA 产出', rate_protein: '蛋白质产出', rate_atp: 'ATP 产出', rate_biomass: '生物质产出',
        cap_all: '资源上限', global: '总产出', click: '点击采集', loot: '拾取奖励', scale: '构造涨价', drain: '外敌袭扰',
        dna_click_cost: '合成 DNA 花费', dna_click_gain: '合成 DNA 产出'
      };
      const EFFECT_LOWER_IS_GOOD = { scale: 1, drain: 1, dna_click_cost: 1 };
      function describeEffect(k, v) {
        if (k === 'queue') return { text: `演化队列 +${v} 格`, good: v > 0 };
        if (k === 'snow_immune') return v ? { text: '不怕冰期减产', good: true } : null;
        if (k === 'click_rna_base') return { text: `手动点 RNA 每次 ${v}`, good: true };
        if (EFFECT_RULES[k] !== 'mul' || typeof v !== 'number' || v === 1) return null;
        const pct = Math.round((v - 1) * 100);
        const good = EFFECT_LOWER_IS_GOOD[k] ? v < 1 : v > 1;
        return { text: `${EFFECT_LABELS[k] || k} ${pct > 0 ? '+' : ''}${pct}%`, good };
      }
      function describeEffects(fx, filter) {
        return Object.entries(fx || {}).map(([k, v]) => describeEffect(k, v))
          .filter(d => d && (filter == null || d.good === filter)).map(d => d.text).join('，');
      }

      /* ---- 节点数据补全（只在加载时跑一次） ----
       * 1. route / kingdom / habitat / sessile / 主角形象：没写就跟着第一个前置
       * 2. tier：没写就 = 前置里最大的 tier + 1
       * 3. 多细胞之后写了 mix（'d'=DNA 'p'=蛋白质 'a'=ATP 'b'=生物质）的节点，花费按「在路线上走到第几步」自动算：
       *    level = 10 × 第几步 / 这条路线到物种一共几步（有多个物种就取平均），
       *    花费 = 路线权重 × 起步价 × (终点价 / 起步价)^(level/10)，路线越长每步越便宜，总花费差不多
       * 4. 叶子（isLeaf）= 最后一步：finale、物种形态 */
      const AUTO_COST_BASE0  = { dna: 165, protein: 125, atp: 85,  biomass: 105 };
      const AUTO_COST_BASE10 = { dna: 1420, protein: 1120, atp: 1220, biomass: 1040 };
      const MIX_RES = { d: 'dna', p: 'protein', a: 'atp', b: 'biomass' };
      const EVO_CHILDREN = {};
      const LEAF_BY_SPECIES = {};
      (function finalizeEvoNodes() {
        const INHERIT = ['route', 'kingdom', 'habitat', 'sessile'];
        const toList = (v) => (Array.isArray(v) ? v : (v ? [v] : []));
        EVO_NODES.forEach((n) => {
          if (n.isLeaf) {
            n.finale = true;
            if (!n.stage) n.stage = 'sapient';
            if (!n.heroForm && n.species) n.heroForm = n.species;
          }
          const p0 = EVO_BY_ID[(n.prereqs || [])[0]];
          if (p0) {
            INHERIT.forEach((k) => { if (n[k] == null && p0[k] != null) n[k] = p0[k]; });
            if (n.stage && !n.heroForm && p0.heroForm) {
              n.heroForm = p0.heroForm;
              if (!n.heroFallback && p0.heroFallback) n.heroFallback = p0.heroFallback;
            }
            if (n.stage && n.heroForm && !n.heroFallback) {
              const fb = [];
              if (p0.heroForm && p0.heroForm !== n.heroForm) fb.push(p0.heroForm);
              toList(p0.heroFallback).forEach((x) => { if (x !== n.heroForm && !fb.includes(x)) fb.push(x); });
              if (fb.length) n.heroFallback = fb;
            }
            if (n.stage && !n.heroDesc && p0.heroDesc && n.heroForm === p0.heroForm) n.heroDesc = p0.heroDesc;
          }
          if (n.tier == null) n.tier = 1 + Math.max(0, ...(n.prereqs || []).map(p => (EVO_BY_ID[p] && EVO_BY_ID[p].tier) || 0));
          if (!n.parent && n.parent !== null) n.parent = (n.prereqs || [])[0] || null;
          if (n.isLeaf && n.species) {
            LEAF_BY_SPECIES[n.species] = n;
          }
          if (n.stage && !n.stageLabel) n.stageLabel = n.short || n.name;
          if (n.stage && STAGE_RANK[n.stage] == null) STAGE_RANK[n.stage] = 5;
        });
        // 子节点索引 + 自动花费
        EVO_NODES.forEach(n => (n.prereqs || []).forEach(p => { (EVO_CHILDREN[p] = EVO_CHILDREN[p] || []).push(n.id); }));
        const depth = {};
        const getDepth = (n) => {
          if (depth[n.id] != null) return depth[n.id];
          const ps = (n.prereqs || []).map(p => EVO_BY_ID[p]).filter(p => p && p.mix);
          return (depth[n.id] = 1 + Math.max(0, ...ps.map(getDepth)));
        };
        const leavesUnder = (id, acc = new Set()) => {
          const n = EVO_BY_ID[id];
          if (n.isLeaf) acc.add(id);
          (EVO_CHILDREN[id] || []).forEach(c => leavesUnder(c, acc));
          return acc;
        };
        EVO_NODES.forEach((n) => {
          if (!n.mix || n.cost) return;
          const d = getDepth(n);
          const leaves = [...leavesUnder(n.id)].map(id => getDepth(EVO_BY_ID[id]));
          if (!leaves.length) leaves.push(d);
          const L = leaves.reduce((s, N) => s + 10 * d / N, 0) / leaves.length;
          const w = n.isLeaf ? 1.0 : leaves.reduce((s, N) => s + Math.pow(5.5 / N, 0.85), 0) / leaves.length;
          n.cost = {};
          n.costLevel = Math.round(L * 10) / 10;
          for (const ch of n.mix) {
            const r = MIX_RES[ch];
            if (!r) continue;
            const v = w * AUTO_COST_BASE0[r] * Math.pow(AUTO_COST_BASE10[r] / AUTO_COST_BASE0[r], L / 10);
            n.cost[r] = Math.round(v / 5) * 5;
          }
        });
        // 效果说明 / 长处短处
        EVO_NODES.forEach((n) => {
          if (n.effects && !n.effectDesc) n.effectDesc = describeEffects(n.effects);
          if (n.kind === 'fork' && n.effects) {
            const good = describeEffects(n.effects, true);
            const bad = describeEffects(n.effects, false);
            if (!n.pros) n.pros = n.pro ? (good ? `${n.pro}：${good}` : n.pro) : good;
            if (!n.cons) n.cons = n.con ? (bad ? `${n.con}：${bad}` : n.con) : (bad || '没有明显短处');
          }
        });
      })();

      const CRISES = {
        oxidation: {
          id: 'oxidation',
          title: '氧气危机',
          penaltyDesc: '氧气中毒：RNA 与蛋白 -30%',
          desc: '海里蓝藻放出大量氧气！先研究「有氧呼吸」，再消耗蛋白质与 ATP 适应氧气。',
          resolveCost: { protein: 45, atp: 30 },
          canResolve: (s) => !!s.techs.aerobic_respiration,
          rewardLog: '成功适应氧气！氧气不再有毒，危机适应总产出 +6%。',
          requires: [],                      // 需要先解决的危机
          ageMa: 2420,                       // 爆发时时钟拨到这里
          scene: 'map_crisis_oxygen',
          penaltyRates: { rna: 0.70, protein: 0.70 },
          rewardAdd: 0.06,
          startLogs: ['⚠ 氧气危机：海里氧气过多导致中毒！先研究「有氧呼吸」再点顶部红条解除。'],
          toast: '⚠ 氧气危机爆发！',
          goal: '⚠ 先研究「有氧呼吸」并解除氧气危机',
          statusLabel: '⚠ 氧毒受抑',
          badgeCls: 'bg-rose-700 text-white'
        },
        snowball: {
          id: 'snowball',
          title: '全球冰封',
          penaltyDesc: '海水结冰：产出 -35%（热泉流不怕）',
          desc: '地球冻成雪球！消耗 ATP 与生物质合成抗冻蛋白扛过去。',
          resolveCost: { atp: 110, biomass: 65 },
          canResolve: () => true,
          rewardLog: '成功熬过冰河期！冰雪融化带来大量养分，危机适应总产出 +6%。',
          requires: ['oxidation'],
          ageMa: 720,
          scene: 'map_crisis_snowball',
          penaltyRates: { rna: 0.65, dna: 0.65, protein: 0.65, biomass: 0.65 },
          immuneEffect: 'snow_immune',       // 有这个效果的路线不受减产
          rewardAdd: 0.06,
          startLogs: [
            '⚠ 全球冰封：海面结冰减产！攒够 ATP 和生物质点顶部红条抗寒过关。',
            '头顶的海冰往下渗出又冷又咸的卤水，冻成一根根冰柱，正慢慢长向海底。'
          ],
          toast: '⚠ 全球冰封降临！',
          goal: '⚠ 攒 ATP 和生物质解除冰封危机',
          statusLabel: '❄ 冰期受抑',
          badgeCls: 'bg-sky-700 text-white'
        },

        /* ---- 路线危机（设计规格 §3）：只有路线上带 crisis 的节点会触发，所以每条路线只遇到跟它有关的 ----
         * gate:true      危机没过去之前，不能继续走进化节点
         * showCost:true  红条上自动写出过关花费（花费可能因路线而变）
         * visual         画面特效：'snowball' 冰雪 / 'oxidation' 藻华浑水
         * variant(s)     按路线改写部分字段（返回要覆盖的字段，或 null）；外部一律用 getCrisisDef() 取 */
        ord_ice: {
          id: 'ord_ice',
          title: '奥陶纪末冰期',
          penaltyDesc: '海水变冷变浅：RNA、蛋白质、生物质 -30%',
          desc: '南边的大陆盖满冰川，海面下降，浅海一片片干掉。冰期过去之前没法继续进化。',
          resolveCost: { atp: 200, biomass: 145 },
          canResolve: () => true,
          rewardLog: '熬过了奥陶纪末冰期！活下来的生物占满了空出来的海，危机适应总产出 +6%。',
          requires: ['snowball'],
          ageMa: 445,
          scene: 'map_crisis_ord_ice',
          visual: 'snowball', gate: true, showCost: true,
          penaltyRates: { rna: 0.70, protein: 0.70, biomass: 0.70 },
          immuneEffect: 'snow_immune',
          rewardAdd: 0.06,
          startLogs: ['⚠ 奥陶纪末冰期：冰川扩张，浅海大片干涸，很多海里的生物没能活下来。攒够资源点顶部红条过关。'],
          toast: '⚠ 奥陶纪末冰期来了！',
          goal: '⚠ 攒 ATP 和生物质，熬过奥陶纪末冰期',
          statusLabel: '❄ 冰期受抑',
          badgeCls: 'bg-sky-700 text-white'
        },
        anoxia: {
          id: 'anoxia',
          title: '泥盆纪晚期海洋缺氧',
          penaltyDesc: '海水缺氧发臭：ATP -40%、生物质 -30%、蛋白质 -20%',
          desc: '陆上植物把大量泥土和养料冲进海里，藻类疯长又烂掉，海水里的氧气越来越少。',
          resolveCost: { atp: 270, protein: 210 },
          canResolve: () => true,
          rewardLog: '撑过了海洋缺氧！海水重新变清，危机适应总产出 +6%。',
          requires: ['snowball'],
          ageMa: 372,
          scene: 'map_crisis_anoxia',
          visual: 'oxidation', gate: true, showCost: true,
          penaltyRates: { atp: 0.60, biomass: 0.70, protein: 0.80 },
          rewardAdd: 0.06,
          startLogs: ['⚠ 泥盆纪晚期海洋缺氧：海水发臭缺氧，大批鱼类和珊瑚死去。攒够资源点顶部红条过关。'],
          toast: '⚠ 海洋缺氧！',
          goal: '⚠ 攒 ATP 和蛋白质，撑过海洋缺氧',
          statusLabel: '⚠ 缺氧受抑',
          badgeCls: 'bg-rose-700 text-white',
          variant: (s) => (getKingdom(s) === 'plant'
            ? { penaltyRates: { atp: 0.85, biomass: 0.90 }, penaltyDesc: '海藻自己会放氧气：只有 ATP -15%、生物质 -10%' }
            : null)
        },
        permian: {
          id: 'permian',
          title: '二叠纪末大灭绝',
          penaltyDesc: '火山喷发、天地大热：所有产出 -40%',
          desc: '西伯利亚的大火山喷了几十万年，空气变热、海水变酸，绝大多数物种都消失了。',
          resolveCost: { dna: 360, atp: 400, biomass: 310 },
          canResolve: () => true,
          rewardLog: '挺过了史上最惨的大灭绝！空出来的世界任你发展，危机适应总产出 +6%。',
          requires: ['snowball'],
          ageMa: 252,
          scene: 'map_crisis_permian',
          gate: true, showCost: true,
          penaltyRates: { rna: 0.60, dna: 0.60, protein: 0.60, atp: 0.60, biomass: 0.60 },
          rewardAdd: 0.06,
          startLogs: ['⚠ 二叠纪末大灭绝：火山灰遮天、海水变酸，十个物种里活不下一个。攒够资源点顶部红条过关。'],
          toast: '⚠ 二叠纪末大灭绝！',
          goal: '⚠ 攒 DNA、ATP 和生物质，挺过大灭绝',
          statusLabel: '🌋 大灭绝',
          badgeCls: 'bg-red-800 text-white',
          variant: (s) => (s.techs.fungi_lichen
            ? { penaltyRates: { rna: 0.8, dna: 0.8, protein: 0.8, atp: 0.8, biomass: 0.8 }, penaltyDesc: '地衣什么苦都吃过：所有产出只 -20%' }
            : null)
        },
        impact: {
          id: 'impact',
          title: '白垩纪末小行星',
          penaltyDesc: '天黑了好几年：所有产出 -45%',
          desc: '一颗大石头从天上砸进海湾，烟尘遮住太阳好几年，恐龙和很多大动物都没了。',
          resolveCost: { dna: 430, atp: 480, biomass: 390 },
          canResolve: () => true,
          rewardLog: '熬过了小行星撞击后的漫长黑夜！太阳重新出来，危机适应总产出 +6%。',
          requires: ['snowball'],
          ageMa: 66,
          scene: 'map_crisis_impact',
          gate: true, showCost: true,
          penaltyRates: { rna: 0.55, dna: 0.55, protein: 0.55, atp: 0.55, biomass: 0.55 },
          rewardAdd: 0.06,
          startLogs: ['⚠ 白垩纪末小行星：天上掉下一座山那么大的石头，世界陷入黑暗。攒够资源点顶部红条过关。'],
          toast: '⚠ 小行星撞击！',
          goal: '⚠ 攒 DNA、ATP 和生物质，熬过撞击后的黑暗',
          statusLabel: '☄ 撞击冬天',
          badgeCls: 'bg-stone-800 text-white',
          variant: (s) => {
            if (getKingdom(s) === 'fungi') {
              return {
                title: '白垩纪末小行星（真菌的好机会）',
                penaltyDesc: '满地腐木：生物质 +30%',
                desc: '大石头砸下来，天黑了好几年，大树大兽成片死去——对真菌来说，到处都是吃的。',
                resolveCost: { dna: 320, atp: 360, biomass: 290 },
                penaltyRates: { biomass: 1.30 },
                rewardAdd: 0.09,
                rewardLog: '在撞击后的黑暗里大吃了一顿！真菌铺满了整个世界，危机适应总产出 +9%。',
                statusLabel: '🍄 腐木盛宴',
                badgeCls: 'bg-amber-700 text-white'
              };
            }
            if (s.techs.sau_pterosaur) {
              return {
                title: '白垩纪末小行星（翼龙更难）',
                penaltyDesc: '个头大、吃得多，又找不到鱼：所有产出 -55%',
                resolveCost: { dna: 640, atp: 720, biomass: 580 },
                penaltyRates: { rna: 0.45, dna: 0.45, protein: 0.45, atp: 0.45, biomass: 0.45 }
              };
            }
            return null;
          }
        }
      };

      // 取危机定义（已按当前路线套上 variant）；外部一律用这个，不要直接读 CRISES[id]
      function getCrisisDef(cid, s = state) {
        const base = CRISES[cid];
        if (!base) return null;
        if (typeof base.variant !== 'function') return base;
        const v = base.variant(s);
        return v ? Object.assign({}, base, v) : base;
      }

      /* 场景地图表：key = assets_manifest 里的图片 key。
       * epoch：现有海底全景图的纪元号（决定背景小生物、波光等叠画，见 map_layouts.js 的 minEpoch）。
       * fallback：图还没画好 / 加载失败时用哪张现成的图代替（会一直往下找，最后是 map_ep1_hadean）。
       * enterLog：第一次进入这个场景时写一条里程碑日志。 */
      const SCENE_MAPS = {
        map_ep1_hadean:      { label: '冥古宙 · 荒芜原始海', epoch: 1 },
        map_ep2_archean:     { label: '太古宙 · 叠层石浅海', epoch: 2, fallback: 'map_ep1_hadean', enterLog: '浅海岩石长出蓝藻叠层石，开始释放氧气泡，海水逐渐清澈。' },
        map_ep3_proterozoic: { label: '元古宙 · 海藻阳光海', epoch: 3, fallback: 'map_ep2_archean', enterLog: '石拱门长出成片海带林，阳光照进清澈浅海！' },
        map_ep4_cambrian:    { label: '寒武纪 · 五彩珊瑚海', epoch: 4, fallback: 'map_ep3_proterozoic', enterLog: '寒武纪生命大爆发：五彩珊瑚礁盛开，三叶虫与奇虾游入海湾！' },
        map_ep5_devonian:    { label: '泥盆纪 · 绿洲海岸',   epoch: 5, fallback: 'map_ep4_cambrian', enterLog: '岸边断崖长出苔藓与远古蕨类，绿洲海岸已适合智慧生命登陆！' },
        map_crisis_oxygen:   { label: '危机 · 氧毒藻华海',   epoch: 3, fallback: 'map_ep3_proterozoic' },
        map_crisis_snowball: { label: '危机 · 全球冰封海',   epoch: 3, fallback: 'map_ep3_proterozoic' },
        // ---- 设计规格 4.1 的新场景（美术交付前沿着 fallback 链用相近的图代替） ----
        map_ord_cephalopod_reef: { label: '奥陶纪 · 头足类礁海',   epoch: 5, fallback: 'map_ep4_cambrian', enterLog: '奥陶纪的海里长满了礁石，头足类的长壳在礁间游来游去。' },
        map_ocean_den:           { label: '海底石穴聚落',          epoch: 5, fallback: 'map_ord_cephalopod_reef', enterLog: '海底的石缝和洞穴成了聪明生物的家。' },
        map_kelp_forest:         { label: '巨藻森林',              epoch: 5, fallback: 'map_ep3_proterozoic', enterLog: '一根根巨藻从海底长到海面，连成一片水下森林。' },
        map_sil_tidal:           { label: '志留纪 · 潮间带滩涂',   epoch: 5, fallback: 'map_ep5_devonian', enterLog: '潮水退去，滩涂上留下一个个水洼，第一批生物开始试着上岸。' },
        map_early_land:          { label: '奥陶纪 · 苔藓荒原',     epoch: 5, fallback: 'map_ep5_devonian', enterLog: '第一批绿色爬上了光秃秃的岩石，陆地开始变得湿润。' },
        map_carb_swamp:          { label: '石炭纪 · 巨蕨沼泽',     epoch: 5, fallback: 'map_ep5_devonian', enterLog: '石炭纪的沼泽里长满了比房子还高的蕨类，空气里氧气特别足。' },
        map_fungal_underworld:   { label: '腐木林与地下菌网',      epoch: 5, fallback: 'map_carb_swamp', enterLog: '倒下的大树没人能分解，菌丝钻进去，在地下织成一张大网。' },
        map_perm_basin:          { label: '二叠纪 · 干旱盆地',     epoch: 5, fallback: 'map_early_land', enterLog: '大陆连成一整块，内陆又干又热，到处是红色的岩石。' },
        map_crisis_permian:      { label: '危机 · 二叠纪末大灭绝', epoch: 5, fallback: 'map_perm_basin' },
        map_meso_forest:         { label: '中生代 · 苏铁森林',     epoch: 5, fallback: 'map_carb_swamp', enterLog: '大灭绝之后，苏铁和松柏长成新的森林，恐龙时代开始了。' },
        map_crisis_impact:       { label: '危机 · 小行星撞击',     epoch: 5, fallback: 'map_perm_basin' },
        map_ceno_grassland:      { label: '新生代 · 草原林地',     epoch: 5, fallback: 'map_meso_forest', enterLog: '小草铺满了大地，林子边上出现了成片的草原。' },
        map_ceno_coast:          { label: '新生代 · 近海',         epoch: 5, fallback: 'map_sil_tidal', enterLog: '温暖的近海里鱼群成团，海岸边一片热闹。' },
        map_crisis_ord_ice:      { label: '危机 · 奥陶纪末冰期',   epoch: 3, fallback: 'map_crisis_snowball' },
        map_crisis_anoxia:       { label: '危机 · 泥盆纪缺氧海',   epoch: 3, fallback: 'map_crisis_oxygen' }
      };
      const DEFAULT_SCENE = 'map_ep1_hadean';
      // 「环境: 预览」按钮轮流显示的纪元图
      const PREVIEW_SCENES = ['map_ep1_hadean', 'map_ep2_archean', 'map_ep3_proterozoic', 'map_ep4_cambrian', 'map_ep5_devonian'];

      const GENE_CHANNELS = [
        { id: 'replication', name: '加速复制', desc: '每点：RNA、DNA 自动产出 +8%', color: 'text-teal-800', badgeBg: 'bg-teal-50 border-teal-200' },
        { id: 'synthesis',   name: '加速长身体', desc: '每点：蛋白质、生物质自动产出 +9%', color: 'text-orange-800', badgeBg: 'bg-orange-50 border-orange-200' },
        { id: 'bioenergy',   name: '强化供能', desc: '每点：ATP +10%，所有上限 +4%', color: 'text-amber-800', badgeBg: 'bg-amber-50 border-amber-200' }
      ];

      /* =====================================================================
       * 物种图谱：9 个类群 × 23 个物种（设计规格 2.5）
       * 物种不能自由挑：由进化路线最后一步（EVO_NODES 里 isLeaf 的节点）决定。
       * era0Fx：物种定下来后，进化期剩下的时间里就生效的类群加成（键同 EFFECT_RULES）。
       * ===================================================================== */
      const GENERA = [
        {
          id: 'humanoid', kingdom: 'animal',
          name: '类人',
          shortName: '类人',
          latin: '灵长支系',
          badgeCls: 'bg-amber-100 text-amber-900 border-amber-300',
          sharedTrait: { name: '双手灵巧', desc: '做工具和盖房快 12%，什么地形都能住。' },
          era0Desc: 'DNA 与神经产出 +10%',
          era0Fx: { rate_dna: 1.1 }
        },
        {
          id: 'carnivora', kingdom: 'animal',
          name: '兽类',
          shortName: '兽类',
          latin: '食肉哺乳系',
          badgeCls: 'bg-orange-100 text-orange-900 border-orange-300',
          sharedTrait: { name: '嗅觉灵敏', desc: '打猎与探路收益 +18%，风雪天不受影响。' },
          era0Desc: '手动采集与杀病毒奖励 +16%',
          era0Fx: { click: 1.16, loot: 1.16 }
        },
        {
          id: 'reptilian', kingdom: 'animal',
          name: '爬行类',
          shortName: '爬行',
          latin: '鳞甲变温系',
          badgeCls: 'bg-emerald-100 text-emerald-900 border-emerald-300',
          sharedTrait: { name: '厚鳞耐旱', desc: '口粮和饮水省 18%，天生鳞片减伤 15%。' },
          era0Desc: '资源上限 +8% · 外敌袭扰少 25%',
          era0Fx: { cap_all: 1.08, drain: 0.75 }
        },
        {
          id: 'avian', kingdom: 'animal',
          name: '鸟类',
          shortName: '鸟类',
          latin: '中空羽翼系',
          badgeCls: 'bg-sky-100 text-sky-900 border-sky-300',
          sharedTrait: { name: '轻骨远视', desc: '盖房省石料 20%，视野和预警范围翻倍。' },
          era0Desc: 'ATP +12% · 鞭毛加速 +15%',
          era0Fx: { rate_atp: 1.12 }
        },
        {
          id: 'insectoid', kingdom: 'animal',
          name: '节肢',
          shortName: '节肢',
          latin: '外骨骼系',
          badgeCls: 'bg-lime-100 text-lime-900 border-lime-300',
          sharedTrait: { name: '甲壳分工', desc: '建筑涨价更慢，人再多也不容易乱。' },
          era0Desc: '蛋白质 +10% · 器官涨价慢 3%',
          era0Fx: { rate_protein: 1.1, scale: 0.97 }
        },
        {
          id: 'aquatic_symbiotic', kingdom: 'animal',
          name: '水栖',
          shortName: '水栖',
          latin: '海洋智慧系',
          badgeCls: 'bg-teal-100 text-teal-900 border-teal-300',
          sharedTrait: { name: '亲水体质', desc: '海边捕捞 +25%，生物合成快 15%。' },
          era0Desc: 'RNA 与生物质 +10%',
          era0Fx: { rate_rna: 1.1, rate_biomass: 1.1 }
        },
        {
          id: 'amphibian', kingdom: 'animal',
          name: '两栖',
          shortName: '两栖',
          latin: '湿皮两栖系',
          badgeCls: 'bg-cyan-100 text-cyan-900 border-cyan-300',
          sharedTrait: { name: '水陆两栖', desc: '水边和陆上都能住，捕鱼和采集 +12%。' },
          era0Desc: 'RNA 与 ATP +8%',
          era0Fx: { rate_rna: 1.08, rate_atp: 1.08 }
        },
        {
          id: 'plant', kingdom: 'plant',
          name: '植物',
          shortName: '植物',
          latin: '光合扎根系',
          badgeCls: 'bg-green-100 text-green-900 border-green-300',
          sharedTrait: { name: '光合作用', desc: '晒太阳就能长，口粮需求 -25%，但很难搬家。' },
          era0Desc: 'ATP 与生物质 +10%',
          era0Fx: { rate_atp: 1.1, rate_biomass: 1.1 }
        },
        {
          id: 'fungi', kingdom: 'fungi',
          name: '真菌',
          shortName: '真菌',
          latin: '分解菌网系',
          badgeCls: 'bg-yellow-100 text-yellow-900 border-yellow-300',
          sharedTrait: { name: '分解循环', desc: '垃圾和尸体都能变成养料，仓库损耗 -30%。' },
          era0Desc: '资源上限 +8% · 拾取 +15%',
          era0Fx: { cap_all: 1.08, loot: 1.15 }
        }
      ];

      const SPECIES_CATALOG = [
        {
          id: 'homo_sapiens', genusId: 'humanoid', name: '人类', clade: '全能均衡',
          tagline: '脑子活、适应快，没有明显短板',
          lore: '擅长造工具、生火和团队配合，不管分到什么地形都能稳步发展。',
          posTraits: [
            { name: '善于创造', desc: '大工程与关键科技省 10% 资源。' },
            { name: '适应力强', desc: '基因加点效果 +15%。' }
          ],
          negTrait: { name: '想法太多', desc: '各执己见，早期征兵慢 10%。' }
        },
        {
          id: 'homo_borealis', genusId: 'humanoid', name: '冰原人', clade: '耐寒力士',
          tagline: '体格壮实不怕冻，擅长采石与打大猎物',
          lore: '在冰川边磨练出的强壮人族，力气大、手艺稳，就是吃得比一般人多。',
          posTraits: [
            { name: '耐寒体格', desc: '冬天减产减半，采石与打猎 +22%。' },
            { name: '打磨老手', desc: '石器、骨器制作效率 +15%。' }
          ],
          negTrait: { name: '饭量大', desc: '消耗体力快，口粮需求 +15%。' }
        },
        {
          id: 'lupine', genusId: 'carnivora', name: '狼族', clade: '群猎战团',
          tagline: '成群结队打猎，闲置人口自动出去找肉吃',
          lore: '靠叫声配合围猎的群居兽族，战斗和跑图极强，但不爱种庄稼。',
          posTraits: [
            { name: '狼群围猎', desc: '打猎与守家战力 +25%。' },
            { name: '长途奔袭', desc: '探路和商队速度快 20%。' }
          ],
          negTrait: { name: '只爱吃肉', desc: '种地效率 -20%（闲人会自动去打猎）。' }
        },
        {
          id: 'felid', genusId: 'carnivora', name: '猫族', clade: '夜行巧匠',
          tagline: '夜里精神好、手巧好奇，就是讨厌干重活',
          lore: '反应极快、眼神好，喜欢研究稀奇玩意，但让他们下矿砍树就容易犯懒。',
          posTraits: [
            { name: '夜行伏击', desc: '夜间干活与单兵打猎 +28%。' },
            { name: '手巧好奇', desc: '精细手工与科研产出 +12%。' }
          ],
          negTrait: { name: '不爱苦力', desc: '挖矿和砍树速度 -12%。' }
        },
        {
          id: 'gecko', genusId: 'reptilian', name: '壁虎族', clade: '攀岩伪装',
          tagline: '能爬峭壁会变色保命，但天冷就犯困',
          lore: '脚掌吸盘能爬垂直岩壁，变色皮肤很难被敌人发现，唯独怕冷。',
          posTraits: [
            { name: '变色伪装', desc: '被袭击时损失减少 35%。' },
            { name: '飞檐走壁', desc: '山地采矿不减速，手工 +15%。' }
          ],
          negTrait: { name: '冷血怕冻', desc: '冬天或冰期干活慢 18%（天热快 12%）。' }
        },
        {
          id: 'tortoisan', genusId: 'reptilian', name: '陆龟族', clade: '重甲长寿',
          tagline: '背着硬壳极难阵亡，寿命长利于攒知识',
          lore: '慢悠悠但稳如泰山，敌人咬不动，老工匠和老学者的手艺能传好几代。',
          posTraits: [
            { name: '厚重龟壳', desc: '伤亡减少 45%，仓库上限 +30%。' },
            { name: '长寿积累', desc: '经验不易断代，科研产出 +15%。' }
          ],
          negTrait: { name: '慢性子', desc: '生娃和排队建造慢 15%。' }
        },
        {
          id: 'corvid', genusId: 'avian', name: '鸦族', clade: '巧嘴智禽', move: 'fly',
          tagline: '聪明爱攒东西、会编复杂工具，但骨头脆',
          lore: '鸟类里最聪明的族群，嘴爪配合能编绳结做机关，平时还喜欢到处藏余粮。',
          posTraits: [
            { name: '爱攒余粮', desc: '知识上限 +22%，粮仓损耗减半。' },
            { name: '巧嘴造物', desc: '工匠制作效率 +14%。' }
          ],
          negTrait: { name: '骨头较脆', desc: '穿不了重甲，近战受伤 +18%。' }
        },
        {
          id: 'pterosaur', genusId: 'avian', name: '翼龙族', clade: '跨海滑翔', move: 'fly',
          tagline: '乘风飞越海峡高山，最讨厌钻地下矿洞',
          lore: '张开皮翼就能顺着海风滑翔百里，捕鱼和跑商无人能及，但施展不开的地方不去。',
          posTraits: [
            { name: '乘风滑翔', desc: '跨海贸易与远海捕鱼 +25%。' },
            { name: '高氧肺活量', desc: '高处干活与能量产出 +18%。' }
          ],
          negTrait: { name: '怕钻山洞', desc: '翅膀展不开，深井挖矿 -18%。' }
        },
        {
          id: 'antid', genusId: 'insectoid', name: '蚁族', clade: '地底蚁巢',
          tagline: '生得快、挖洞猛，擅长在地下种菌养活大军',
          lore: '碰碰触角就能互通消息，全族像一个人一样日夜挖洞建城，只是不擅长跳出常规想问题。',
          posTraits: [
            { name: '极速繁殖', desc: '人口增长速度 +35%。' },
            { name: '擅长挖洞', desc: '地下建房、种菌与采矿 +24%。' }
          ],
          negTrait: { name: '按部就班', desc: '独立搞科研多花 12% 资源。' }
        },
        {
          id: 'mantis', genusId: 'insectoid', name: '螳螂族', clade: '镰刀猎手',
          tagline: '眼神极准、前肢像两把快刀，就是不爱挤着住',
          lore: '复眼测距分毫不差，一对大镰刀既能秒杀猎物也能削石片，但彼此离太近会打架。',
          posTraits: [
            { name: '快刀前肢', desc: '打磨石器与近战打猎 +26%。' },
            { name: '以战养战', desc: '打猎和杀敌战利品 +30%。' }
          ],
          negTrait: { name: '独来独往', desc: '需要独立空间，住房人口上限 -12%。' }
        },
        {
          id: 'octigoran', genusId: 'aquatic_symbiotic', name: '章鱼族', clade: '八腕多开', move: 'swim', queueBonus: 2,
          tagline: '八条触手同时干活，建造队列直接多 2 格',
          lore: '每条腕足都能独立干精细活，皮肤变色就能聊天，只是上岸去干热地区得多备水。',
          posTraits: [
            { name: '八腕多开', desc: '建造队列 +2，手工效率 +22%。' },
            { name: '变色交流', desc: '沟通极快，科研产出 +12%。' }
          ],
          negTrait: { name: '离不开水', desc: '干旱内陆与生火冶炼多花 15%。' }
        },
        {
          id: 'chlorosalamander', genusId: 'amphibian', name: '绿螈族', clade: '晒太阳回血', move: 'swim',
          tagline: '皮肤带叶绿体，晴天晒太阳就能省三成口粮',
          lore: '半透明皮肤里住着共生绿藻，有太阳就不容易饿，断了尾巴也能自己长出来。',
          posTraits: [
            { name: '晒太阳顶饿', desc: '晴天与暖水期口粮消耗 -30%。' },
            { name: '断肢再生', desc: '恢复力惊人，伤病减员 -40%。' }
          ],
          negTrait: { name: '怕阴雨天', desc: '没太阳的阴天或冰期产出 -15%。' }
        },
        {
          id: 'teuthid', genusId: 'aquatic_symbiotic', name: '乌贼族', clade: '发光群游', move: 'swim', heroSprite: 'octigoran',
          tagline: '成群游动、身上会发光，打个闪就能互相通气',
          lore: '一大群乌贼族排成队一起游，皮肤一明一暗就把消息传遍整个族群，晚上也不迷路。',
          posTraits: [
            { name: '发光交流', desc: '夜里也能干活传话，科研和组织效率 +15%。' },
            { name: '成群结队', desc: '人多力量大，集体捕鱼和守家 +20%。' }
          ],
          negTrait: { name: '身子软', desc: '没有骨头和壳，挨打受伤 +20%。' }
        },
        {
          id: 'carcinid', genusId: 'aquatic_symbiotic', name: '蟹族', clade: '重甲筑巢', move: 'swim', heroSprite: 'trilobite',
          tagline: '一身硬甲、两只大钳，住在潮水边的石巢里',
          lore: '退潮时在礁石间搬石筑巢，涨潮就缩回巢里，一对大钳子能夹碎贝壳也能敲石头。',
          posTraits: [
            { name: '重甲护身', desc: '伤亡减少 35%，守家很稳。' },
            { name: '潮汐筑巢', desc: '海边建房和采集贝类 +22%。' }
          ],
          negTrait: { name: '横着走路', desc: '长途行军和搬运慢 15%。' }
        },
        {
          id: 'arachnid', genusId: 'insectoid', name: '蛛族', clade: '织网伏击', heroSprite: 'mantis',
          tagline: '吐丝织网、耐心等猎物上门',
          lore: '能吐出又细又韧的丝，织网、捆东西、搭吊桥都靠它，一张大网能抓住一整群猎物。',
          posTraits: [
            { name: '丝线巧手', desc: '编绳、织网和陷阱 +25%。' },
            { name: '耐心伏击', desc: '设陷阱打猎收获 +20%。' }
          ],
          negTrait: { name: '怕冷', desc: '冬天和冰期干活慢 15%。' }
        },
        {
          id: 'cetacean', genusId: 'aquatic_symbiotic', name: '鲸豚族', clade: '远海歌者', move: 'swim', heroSprite: 'tangfish',
          tagline: '回到大海的哺乳动物，用歌声隔着很远聊天',
          lore: '祖先在陆上住过，后来又回到海里，脑子大、记性好，唱一首歌能传到几十里外。',
          posTraits: [
            { name: '远距歌声', desc: '族群隔得再远也能传话，科研 +15%。' },
            { name: '大海为家', desc: '远海捕鱼和迁徙 +25%。' }
          ],
          negTrait: { name: '上不了岸', desc: '陆地上的活（挖矿、砍树）-30%。' }
        },
        {
          id: 'laminarian', genusId: 'plant', name: '巨藻族', clade: '海底森林', move: 'sessile_water', sessile: true, heroSprite: 'hero_alga',
          tagline: '一大片海带连在一起，随着潮水一起摇',
          lore: '扎根在浅海石头上，叶子长到海面晒太阳，整片海带林靠潮水的起落互相感知。',
          posTraits: [
            { name: '潮汐感知', desc: '能提前知道潮水和天气，减少意外损失 30%。' },
            { name: '连成一片', desc: '族群越大长得越快，人口增长 +20%。' }
          ],
          negTrait: { name: '扎根海底', desc: '离不开浅海，几乎不能搬家。' }
        },
        {
          id: 'arborean', genusId: 'plant', name: '巨木族', clade: '千年古木', move: 'sessile', sessile: true, heroSprite: 'hero_tree_early',
          tagline: '根连着根的大树，活得极久，记得很多事',
          lore: '一棵棵大树在地下用根系连成网，互相分水分养料，一位长老能活上千年。',
          posTraits: [
            { name: '根系连网', desc: '族群之间互通有无，仓库共享 +20%。' },
            { name: '活得极久', desc: '经验不断代，科研产出 +18%。' }
          ],
          negTrait: { name: '长得太慢', desc: '人口增长 -25%。' }
        },
        {
          id: 'cactoid', genusId: 'plant', name: '仙人掌族', clade: '荒漠储水', move: 'sessile', sessile: true, heroSprite: 'hero_fern',
          tagline: '肚子里存满水，一身尖刺谁也不敢碰',
          lore: '住在最干的地方，下一场雨能撑好几个月，浑身的刺让野兽绕着走。',
          posTraits: [
            { name: '储水', desc: '干旱时口粮和饮水消耗 -40%。' },
            { name: '刺甲', desc: '被袭击时损失减少 30%。' }
          ],
          negTrait: { name: '怕涝', desc: '雨季和湿地里产出 -20%。' }
        },
        {
          id: 'dionaean', genusId: 'plant', name: '捕蝇草族', clade: '电闪捕手', move: 'sessile', sessile: true, heroSprite: 'hero_fern',
          tagline: '叶子一碰就合上，靠电信号快速反应',
          lore: '叶片里有像神经一样的电信号，虫子一碰就啪地合上，是植物里反应最快的。',
          posTraits: [
            { name: '电信号', desc: '反应快，打猎和防守 +20%。' },
            { name: '捕食补给', desc: '抓到的猎物能当肥料，口粮 +15%。' }
          ],
          negTrait: { name: '扎根不动', desc: '探索和搬家慢 30%。' }
        },
        {
          id: 'lichenoid', genusId: 'fungi', name: '地衣族', clade: '石上先锋', move: 'sessile', sessile: true, heroSprite: 'hero_lichen',
          tagline: '和藻类搭伙过日子，光秃秃的石头上也能活',
          lore: '真菌和绿藻住在一起，一个出房子一个出饭，冰天雪地、烈日荒原都能慢慢长。',
          posTraits: [
            { name: '耐寒耐旱', desc: '冬天和干旱不减产。' },
            { name: '溶石成土', desc: '采石 +20%，还能把石头变成肥土。' }
          ],
          negTrait: { name: '长得极慢', desc: '人口增长 -30%。' }
        },
        {
          id: 'mycelial', genusId: 'fungi', name: '菌网族', clade: '地下大网', move: 'sessile', sessile: true, heroSprite: 'hero_mycelium',
          tagline: '地下一张大网连着整片林子，全身一起想事情',
          lore: '菌丝在地下连成好几里的大网，哪里有养料、哪里有危险，整张网马上都知道。',
          posTraits: [
            { name: '全身相连', desc: '消息传得极快，组织和科研 +15%。' },
            { name: '分解万物', desc: '垃圾、尸体都能变养料，仓库损耗 -30%。' }
          ],
          negTrait: { name: '见不得光', desc: '大太阳底下干活慢 20%。' }
        },
        {
          id: 'agaric', genusId: 'fungi', name: '伞菌族', clade: '孢子云', move: 'sessile', sessile: true, heroSprite: 'hero_mushroom',
          tagline: '一夜之间冒出一大片蘑菇，风一吹孢子飘满天',
          lore: '平时藏在土里，雨后一夜就长出一片伞盖，抖一抖孢子就能在远处安家。',
          posTraits: [
            { name: '孢子云', desc: '新营地扩张快 30%。' },
            { name: '分解一切', desc: '腐木和落叶都能变成口粮 +15%。' }
          ],
          negTrait: { name: '不耐久', desc: '伞盖很快就烂，个体寿命短，经验难攒 -15%。' }
        }
      ];

      // 补齐叶子节点的物种显示名称与到达日志（依赖 SPECIES_CATALOG）
      EVO_NODES.forEach((n) => {
        if (!n.isLeaf || !n.species) return;
        const sp = SPECIES_CATALOG.find(x => x.id === n.species);
        if (!sp) return;
        if (!n.formLabel) n.formLabel = `${sp.name}的先祖`;
        if (!n.stageLabel) n.stageLabel = `${sp.name} · 智慧萌芽`;
        if (!n.takeLog) n.takeLog = `智慧火种在【${sp.name}】身上点亮！前往「路线展望 / 种族」页选择初始地形并举行仪式，即可导出石器时代档案。`;
        if (sp.sessile && n.sessile == null) n.sessile = true;
      });

      const HABITAT_OPTIONS = [
        { id: 'valley',   evolveBiome: 'grassland', name: '河谷平原', desc: '水草肥美：种地 +20%，最容易建村定居。' },
        { id: 'coastal',  evolveBiome: 'oceanic',   name: '海湾浅滩', desc: '海产丰富：捕鱼与后期钛铁 +12%，打猎毛皮 -5%。' },
        { id: 'highland', evolveBiome: 'volcanic',  name: '火山矿区', desc: '矿脉外露：铜矿 +12%、铁矿 +8%，种地 -10%。' },
        { id: 'savanna',  evolveBiome: 'savanna',   name: '稀树草原', desc: '兽群成片：打猎 +18%、种地 +10%，砍树 -20%。' },
        { id: 'taiga',    evolveBiome: 'taiga',     name: '寒带森林', desc: '大片林海：人口增长 +25%、砍树 +10%，油气 -8%。' },
        { id: 'desert',   evolveBiome: 'desert',    name: '干旱荒漠', desc: '遍地石头：采石 +20%，树少导致砍树 -25%。' }
      ];

      const TRAIT_GROUPS = [
        { id: 'habitat', title: '初始落脚地形', options: HABITAT_OPTIONS }
      ];

      const SEASONS = [
        {
          rnaMult: 1.08, atpMult: 1.0,
          water: { name: '☀ 暖水',       envLabel: '温暖浅海', shortBonus: 'RNA +8%',         desc: '阳光温和充沛，RNA +8%' },
          land:  { name: '☀ 晴暖日照',   envLabel: '晴朗暖季', shortBonus: 'RNA +8%',         desc: '阳光和煦充沛，RNA +8%' }
        },
        {
          rnaMult: 1.02, atpMult: 1.08,
          water: { name: '🌊 洋流富营养', envLabel: '丰沛洋流', shortBonus: 'ATP/蛋白 +8%',    desc: '洋流翻涌带来养分，ATP 与蛋白 +8%，RNA +2%' },
          land:  { name: '🌧 丰沛雨季',   envLabel: '湿润雨季', shortBonus: 'ATP/蛋白 +8%',    desc: '充沛雨水滋润大地，ATP 与蛋白 +8%，RNA +2%' }
        },
        {
          rnaMult: 0.98, atpMult: 1.06,
          water: { name: '🌋 热泉活跃',   envLabel: '热泉暖流', shortBonus: 'ATP/蛋白 +6%',    desc: '海底热泉活跃涌出暖流，ATP 与蛋白 +6%，RNA -2%' },
          land:  { name: '🌤 暖风晴昼',   envLabel: '干暖微风', shortBonus: 'ATP/蛋白 +6%',    desc: '暖风拂过林野，ATP 与蛋白 +6%，RNA -2%' }
        },
        {
          rnaMult: 0.92, atpMult: 0.92,
          water: { name: '❄ 寒流',       envLabel: '微凉海水', shortBonus: '产出 -8%',        desc: '寒流掠过浅海，代谢趋缓，RNA、ATP 与蛋白 -8%' },
          land:  { name: '🍃 凉爽季风',   envLabel: '清凉季风', shortBonus: '产出 -8%',        desc: '清冷季风吹拂原野，RNA、ATP 与蛋白 -8%' }
        }
      ];

      function isLandSeason(evo = null, sceneInfo = null) {
        const sc = sceneInfo || (typeof getSceneInfo === 'function' ? getSceneInfo() : null);
        const view = sc && sc.layout ? sc.layout.view : 'underwater';
        if (view === 'land') return true;
        if (view === 'shore') return !!(evo && evo.rank >= 4 && evo.habitat === 'land');
        return false;
      }

      function getSeasonDisplay(seasonIdx = state.seasonIdx, evo = null, sceneInfo = null) {
        const idx = ((seasonIdx || 0) % SEASONS.length + SEASONS.length) % SEASONS.length;
        const base = SEASONS[idx] || SEASONS[0];
        const land = isLandSeason(evo, sceneInfo);
        const theme = land ? base.land : base.water;
        return {
          idx, land,
          rnaMult: base.rnaMult,
          atpMult: base.atpMult,
          name: theme.name,
          envLabel: theme.envLabel,
          shortBonus: theme.shortBonus,
          desc: theme.desc
        };
      }

      // 连续四季平滑进度 (0.0 → 4.0) 与平滑权重（消除季节切换瞬跳）
      function getSeasonProgress() {
        const idx = ((state.seasonIdx || 0) % SEASONS.length + SEASONS.length) % SEASONS.length;
        const frac = Math.max(0, Math.min(0.9999, (state.seasonTimer || 0) / 40));
        return (idx + frac) % SEASONS.length;
      }

      function smoothstep(edge0, edge1, x) {
        const t = Math.max(0, Math.min(1, (x - edge0) / Math.max(1e-6, edge1 - edge0)));
        return t * t * (3 - 2 * t);
      }

      function getSeasonWeights(progress = getSeasonProgress()) {
        const n = SEASONS.length;
        const p = ((progress % n) + n) % n;
        const i0 = Math.floor(p) % n;
        const i1 = (i0 + 1) % n;
        const f = p - Math.floor(p);
        // 在每个季节最后 38% 区间平滑交叉淡入下一季节，全程无突兀跳变
        const blend = smoothstep(0.62, 1.0, f);
        const w = [0, 0, 0, 0];
        w[i0] = 1 - blend;
        w[i1] += blend;
        return { progress: p, i0, i1, blend, w };
      }

      /* =====================================================================
       * 8 PREHISTORIC ECOLOGICAL DILEMMA EVENTS（史前古生态抉择事件）
       * 每 ~110–160s 温和触发一次，仅以发光小胶囊停驻于舞台顶栏，90s 未点则自动消散。
       * 收益与微幅永久动量严格封顶，保持 Run #1 15–20 分钟与 peakG ≤ 3.2× 的严谨平衡。
       * ===================================================================== */
      const ECO_EVENT_DURATION = 90;
      const ECO_MOMENTUM_CAPS = { global: 0.08, cap: 0.12, rna: 0.14, dna: 0.14, protein: 0.14, atp: 0.14, biomass: 0.14 };

      function nextEcoCooldown() {
        return 110 + Math.random() * 50;
      }

      function pickUnlockedRes(s, preferred) {
        for (const r of preferred) {
          if (s.unlockedRes && s.unlockedRes[r]) return r;
        }
        return 'rna';
      }

      function ecoAmt(caps, resId, ratio, minVal = 4) {
        return Math.max(minVal, Math.round((caps[resId] || 60) * ratio));
      }

      function addEcoMomentum(key, delta) {
        if (!state.ecoMomentum) {
          state.ecoMomentum = { global: 0, cap: 0, rna: 0, dna: 0, protein: 0, atp: 0, biomass: 0 };
        }
        const cap = ECO_MOMENTUM_CAPS[key] || 0.08;
        const prev = state.ecoMomentum[key] || 0;
        const next = Math.min(cap, Number((prev + delta).toFixed(4)));
        state.ecoMomentum[key] = next;
        return next > prev;
      }

      function setEcoBuff(name, resId, mult, sec = 60) {
        state.ecoBuff = { name, resId, mult, remainingSec: sec };
      }

      const ECO_EVENTS = [
        {
          id: 'vent_plume',
          name: '海底热液矿脉涌动',
          shortName: '热液矿脉',
          tag: '地质脉动',
          desc: (evo, land) => land
            ? '深层地热裂隙涌出富含金属离子与还原态硫化物的热泉矿脉，周围养分浓度骤然升高。'
            : '海底黑烟囱剧烈喷涌，高浓度金属硫化物与还原态矿物质随暖流漫过栖息地。',
          choices: (s, evo, caps) => {
            const boostRes = pickUnlockedRes(s, ['protein', 'rna']);
            const boostName = RESOURCES[boostRes].name;
            const investCost = { rna: ecoAmt(caps, 'rna', 0.10, 6) };
            const permCost = { dna: ecoAmt(caps, 'dna', 0.08, 4) };
            const safeRna = ecoAmt(caps, 'rna', 0.055, 5);
            const safeExtraRes = s.unlockedRes.protein ? 'protein' : 'dna';
            const safeExtraAmt = ecoAmt(caps, safeExtraRes, 0.04, 3);
            return [
              {
                label: `引流富集热液`,
                tag: '60s 爆发',
                summary: `60 秒内 ${boostName} 产出 +22%`,
                cost: investCost,
                apply: () => {
                  setEcoBuff(`热液富集 (${boostName}+22%)`, boostRes, 1.22, 60);
                  return `引导热液矿脉：60 秒内 ${boostName} +22%。`;
                }
              },
              {
                label: '驯化耐热催化酶',
                tag: '永久动量',
                summary: `永久 ${boostName} 产出 +2%（上限 +14%）`,
                cost: permCost,
                apply: () => {
                  const ok = addEcoMomentum(boostRes, 0.02);
                  if (!ok) { addResource('rna', safeRna); return `热液适应已达上限，改为采集 +${fmt(safeRna)} RNA。`; }
                  return `催化酶定向适应：永久 ${boostName} 产出 +2%！`;
                }
              },
              {
                label: '顺流稳妥拾取',
                tag: '零风险',
                summary: `立刻获得 +${fmt(safeRna)} RNA、+${fmt(safeExtraAmt)} ${RESOURCES[safeExtraRes].name}`,
                cost: {},
                apply: () => {
                  addResource('rna', safeRna);
                  addResource(safeExtraRes, safeExtraAmt);
                  return `顺流采集热液矿质：+${fmt(safeRna)} RNA、+${fmt(safeExtraAmt)} ${RESOURCES[safeExtraRes].name}。`;
                }
              }
            ];
          }
        },
        {
          id: 'warm_current',
          name: '浅海暖流营养潮',
          shortName: '暖流营养潮',
          tag: '洋流机遇',
          desc: (evo, land) => land
            ? '温暖湿润的海洋季风带来丰沛水汽与有机尘埃，河谷与浅滩迎来罕见的营养丰收期。'
            : '赤道暖流改道掠过浅海陆架，将深处丰富的溶解无机盐与有机分子推向透光层。',
          choices: (s, evo, caps) => {
            const payRes = pickUnlockedRes(s, ['atp', 'rna']);
            const investCost = { [payRes]: ecoAmt(caps, payRes, 0.10, 6) };
            const permCost = { rna: ecoAmt(caps, 'rna', 0.09, 6) };
            const safeRna = ecoAmt(caps, 'rna', 0.055, 5);
            const safeDna = ecoAmt(caps, 'dna', 0.045, 3);
            return [
              {
                label: '全速代谢吸收',
                tag: '60s 增益',
                summary: '60 秒内全资源总产出 +10%',
                cost: investCost,
                apply: () => {
                  setEcoBuff('暖流盛期 (+10%)', 'all', 1.10, 60);
                  return '乘暖流全速代谢：60 秒内全资源总产出 +10%。';
                }
              },
              {
                label: '扩容储能囊泡',
                tag: '永久动量',
                summary: '永久全资源上限 +2.5%（上限 +12%）',
                cost: permCost,
                apply: () => {
                  const ok = addEcoMomentum('cap', 0.025);
                  if (!ok) { addResource('rna', safeRna); return `储能扩容已满，改为吸收 +${fmt(safeRna)} RNA。`; }
                  return '储能膜囊升级：永久全资源上限 +2.5%！';
                }
              },
              {
                label: '稳态漂流摄取',
                tag: '零风险',
                summary: `立刻获得 +${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA`,
                cost: {},
                apply: () => {
                  addResource('rna', safeRna);
                  addResource('dna', safeDna);
                  return `稳态汲取暖流养分：+${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA。`;
                }
              }
            ];
          }
        },
        {
          id: 'hgt_window',
          name: '基因水平转移窗口',
          shortName: '水平转移',
          tag: '遗传奇遇',
          desc: (evo) => evo.rank >= 4
            ? '共生微生物与古老病毒载体带来一段罕见的可融合基因片段，种群迎来跨谱系水平基因转移窗口。'
            : '周边解体菌群释放出大量游离质粒与完整基因片段，细胞膜正处于罕见的高通透窗口。',
          choices: (s, evo, caps) => {
            const permCost = { rna: ecoAmt(caps, 'rna', 0.09, 6), dna: ecoAmt(caps, 'dna', 0.06, 4) };
            const burstCost = { rna: ecoAmt(caps, 'rna', 0.08, 5) };
            const dnaBonus = ecoAmt(caps, 'dna', 0.04, 3);
            const safeRna = ecoAmt(caps, 'rna', 0.06, 5);
            const safeDna = ecoAmt(caps, 'dna', 0.04, 3);
            return [
              {
                label: '深度整合外源片段',
                tag: '永久动量',
                summary: `永久总产出 +1.5%（上限 +8%）并立刻 +${fmt(dnaBonus)} DNA`,
                cost: permCost,
                apply: () => {
                  addResource('dna', dnaBonus);
                  const ok = addEcoMomentum('global', 0.015);
                  return ok
                    ? `成功整合外源有利基因：永久总产出 +1.5%，+${fmt(dnaBonus)} DNA！`
                    : `外源整合已趋上限，直接吸收 +${fmt(dnaBonus)} DNA。`;
                }
              },
              {
                label: '触发质粒复制共振',
                tag: '60s 爆发',
                summary: '60 秒内 DNA 产出 +24%',
                cost: burstCost,
                apply: () => {
                  setEcoBuff('质粒共振 (DNA+24%)', 'dna', 1.24, 60);
                  return '质粒复制共振开启：60 秒内 DNA 产出 +24%。';
                }
              },
              {
                label: '拆解回收游离碱基',
                tag: '零风险',
                summary: `立刻获得 +${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA`,
                cost: {},
                apply: () => {
                  addResource('rna', safeRna);
                  addResource('dna', safeDna);
                  return `安全拆解游离质粒：+${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA。`;
                }
              }
            ];
          }
        },
        {
          id: 'meteor_organics',
          name: '陨石有机微粒降落',
          shortName: '星尘有机雨',
          tag: '天外馈赠',
          desc: () => '一颗碳质球粒陨石在高层大气解体，富含氨基酸、核碱基与磷化物的宇宙尘埃缓缓沉降。',
          choices: (s, evo, caps) => {
            const targetRes = pickUnlockedRes(s, ['protein', 'rna']);
            const targetName = RESOURCES[targetRes].name;
            const burstCost = { rna: ecoAmt(caps, 'rna', 0.09, 6) };
            const permCost = { dna: ecoAmt(caps, 'dna', 0.08, 4) };
            const dnaTip = ecoAmt(caps, 'dna', 0.035, 3);
            const r1 = pickUnlockedRes(s, ['protein', 'dna']);
            const r2 = pickUnlockedRes(s, ['atp', 'rna']);
            const a1 = ecoAmt(caps, r1, 0.05, 4);
            const a2 = ecoAmt(caps, r2, 0.05, 4);
            return [
              {
                label: '定向合成外星氨基酸',
                tag: '60s 爆发',
                summary: `60 秒内 ${targetName} +24% 并立刻 +${fmt(dnaTip)} DNA`,
                cost: burstCost,
                apply: () => {
                  addResource('dna', dnaTip);
                  setEcoBuff(`星尘合成 (${targetName}+24%)`, targetRes, 1.24, 60);
                  return `利用碳质微粒加速合成：60 秒内 ${targetName} +24%，+${fmt(dnaTip)} DNA。`;
                }
              },
              {
                label: '磷脂星尘结构强化',
                tag: '永久动量',
                summary: '永久全资源上限 +2.5% 且 DNA 产出 +1.5%',
                cost: permCost,
                apply: () => {
                  const cOk = addEcoMomentum('cap', 0.025);
                  const dOk = addEcoMomentum('dna', 0.015);
                  if (!cOk && !dOk) { addResource(r1, a1); return `结构强化已达上限，改为拾取 +${fmt(a1)} ${RESOURCES[r1].name}。`; }
                  return '磷脂结构强化：永久全上限 +2.5%、DNA 产出 +1.5%！';
                }
              },
              {
                label: '直接拾取降落微粒',
                tag: '零风险',
                summary: `立刻获得 +${fmt(a1)} ${RESOURCES[r1].name}、+${fmt(a2)} ${RESOURCES[r2].name}`,
                cost: {},
                apply: () => {
                  addResource(r1, a1);
                  addResource(r2, a2);
                  return `直接收集星尘有机颗粒：+${fmt(a1)} ${RESOURCES[r1].name}、+${fmt(a2)} ${RESOURCES[r2].name}。`;
                }
              }
            ];
          }
        },
        {
          id: 'ocean_storm_mix',
          name: '古海洋风暴混合',
          shortName: '古海风暴',
          tag: '大气翻涌',
          desc: (evo, land) => land
            ? '超级热带气旋横扫古大陆边缘，暴雨冲刷岩层带来海量矿质养分，也考验着种群的韧性。'
            : '古海洋超级风暴掀起深层上升流，把沉积千年的磷氮养分与矿物质翻涌至表层水域。',
          choices: (s, evo, caps) => {
            const payRes = pickUnlockedRes(s, ['atp', 'protein', 'rna']);
            const boostRes = pickUnlockedRes(s, ['biomass', 'protein', 'rna']);
            const boostName = RESOURCES[boostRes].name;
            const safeRes = pickUnlockedRes(s, ['atp', 'rna']);
            const safeAmt = ecoAmt(caps, safeRes, 0.055, 5);
            return [
              {
                label: '乘上升流抢占先机',
                tag: '60s 爆发',
                summary: `60 秒内 ${boostName} 产出 +24%`,
                cost: { [payRes]: ecoAmt(caps, payRes, 0.10, 6) },
                apply: () => {
                  setEcoBuff(`上升流红利 (${boostName}+24%)`, boostRes, 1.24, 60);
                  return `抓住上升流翻涌时机：60 秒内 ${boostName} 产出 +24%。`;
                }
              },
              {
                label: '锻造抗逆风暴基因',
                tag: '永久动量',
                summary: '永久总产出 +1.5%（上限 +8%）',
                cost: { dna: ecoAmt(caps, 'dna', 0.08, 4) },
                apply: () => {
                  const ok = addEcoMomentum('global', 0.015);
                  if (!ok) { addResource(safeRes, safeAmt); return `抗逆动量已满，改为回收 +${fmt(safeAmt)} ${RESOURCES[safeRes].name}。`; }
                  return '风暴筛选出高韧性个体：永久总产出 +1.5%！';
                }
              },
              {
                label: '蛰伏避险拾遗',
                tag: '零风险',
                summary: `立刻 +${fmt(safeAmt)} ${RESOURCES[safeRes].name}，60s RNA +6%`,
                cost: {},
                apply: () => {
                  addResource(safeRes, safeAmt);
                  setEcoBuff('风暴拾遗 (RNA+6%)', 'rna', 1.06, 60);
                  return `沉潜避开乱流并拾取养分：+${fmt(safeAmt)} ${RESOURCES[safeRes].name}，60 秒 RNA +6%。`;
                }
              }
            ];
          }
        },
        {
          id: 'intertidal_niche',
          name: '潮间带新生态位',
          shortName: '潮间生态位',
          tag: '生态扩张',
          desc: (evo) => evo.kingdom === 'plant'
            ? '退潮露出的湿润岩滩阳光充足、竞争稀少，正是光合种群抢占登陆前哨的黄金生态位。'
            : (evo.kingdom === 'fungi'
              ? '潮汐线堆积起厚厚的海藻残骸与浮木，营养丰沛，正适合菌丝抢先一步铺开分解网。'
              : '板块抬升造就一片阳光充沛的浅滩潮间带，昼夜涨落间藏着尚未被竞争者占据的新生态位。'),
          choices: (s, evo, caps) => {
            const payRes = pickUnlockedRes(s, ['biomass', 'protein', 'rna']);
            const permRes = pickUnlockedRes(s, ['biomass', 'protein', 'rna']);
            const permName = RESOURCES[permRes].name;
            const safeRes = pickUnlockedRes(s, ['biomass', 'protein', 'rna']);
            const safeAmt = ecoAmt(caps, safeRes, 0.06, 5);
            return [
              {
                label: '派遣先锋群落拓殖',
                tag: '60s 增益',
                summary: '60 秒内全资源总产出 +11%',
                cost: { [payRes]: ecoAmt(caps, payRes, 0.10, 6) },
                apply: () => {
                  setEcoBuff('新生态位 (+11%)', 'all', 1.11, 60);
                  return '先锋群落抢占潮间带：60 秒内全资源总产出 +11%。';
                }
              },
              {
                label: '特化耐潮汐节律基因',
                tag: '永久动量',
                summary: `永久 ${permName} 产出 +2.5%（上限 +14%）`,
                cost: { dna: ecoAmt(caps, 'dna', 0.08, 4) },
                apply: () => {
                  const ok = addEcoMomentum(permRes, 0.025);
                  if (!ok) { addResource(safeRes, safeAmt); return `节律特化已满，转为收获 +${fmt(safeAmt)} ${RESOURCES[safeRes].name}。`; }
                  return `适应潮汐节律：永久 ${permName} 产出 +2.5%！`;
                }
              },
              {
                label: '趁退潮采集残余养分',
                tag: '零风险',
                summary: `立刻获得 +${fmt(safeAmt)} ${RESOURCES[safeRes].name}`,
                cost: {},
                apply: () => {
                  addResource(safeRes, safeAmt);
                  return `采集退潮遗留养分：+${fmt(safeAmt)} ${RESOURCES[safeRes].name}。`;
                }
              }
            ];
          }
        },
        {
          id: 'symbiotic_bloom',
          name: '共生微生物集群',
          shortName: '共生集群',
          tag: '互利共生',
          desc: (evo) => evo.kingdom === 'plant'
            ? '固氮蓝菌与菌根微生物在根际聚集成群，愿用丰沛氮磷与你交换多余的光合碳源。'
            : (evo.kingdom === 'fungi'
              ? '微型绿藻与蓝菌聚拢到菌丝外缘，提议以新鲜光合糖分交换你的矿质溶解酶。'
              : '一群高效固氮与化能微生物游弋在周围，正寻找提供庇护的宿主建立互利共生。'),
          choices: (s, evo, caps) => {
            const boostRes = pickUnlockedRes(s, ['atp', 'dna']);
            const boostName = RESOURCES[boostRes].name;
            const payRes = pickUnlockedRes(s, ['rna', 'atp']);
            const permCostRes = pickUnlockedRes(s, ['protein', 'dna']);
            const safeR1 = pickUnlockedRes(s, ['atp', 'rna']);
            const safeR2 = pickUnlockedRes(s, ['protein', 'dna']);
            const a1 = ecoAmt(caps, safeR1, 0.05, 4);
            const a2 = ecoAmt(caps, safeR2, 0.05, 4);
            return [
              {
                label: '缔结能量共生协议',
                tag: '60s 爆发',
                summary: `60 秒内 ${boostName} 产出 +24%`,
                cost: { [payRes]: ecoAmt(caps, payRes, 0.10, 6) },
                apply: () => {
                  setEcoBuff(`互利共生 (${boostName}+24%)`, boostRes, 1.24, 60);
                  return `与微生物集群互利共生：60 秒内 ${boostName} 产出 +24%。`;
                }
              },
              {
                label: '铭刻长期共生通道',
                tag: '永久动量',
                summary: `永久 ${boostName} +2.5% 且总产出 +1%`,
                cost: { [permCostRes]: ecoAmt(caps, permCostRes, 0.08, 4) },
                apply: () => {
                  const b1 = addEcoMomentum(boostRes, 0.025);
                  const b2 = addEcoMomentum('global', 0.01);
                  if (!b1 && !b2) { addResource(safeR1, a1); return `共生通道已满，改为交换 +${fmt(a1)} ${RESOURCES[safeR1].name}。`; }
                  return `建立稳定共生通道：永久 ${boostName} +2.5%、总产出 +1%！`;
                }
              },
              {
                label: '短暂交换代谢物',
                tag: '零风险',
                summary: `立刻获得 +${fmt(a1)} ${RESOURCES[safeR1].name}、+${fmt(a2)} ${RESOURCES[safeR2].name}`,
                cost: {},
                apply: () => {
                  addResource(safeR1, a1);
                  addResource(safeR2, a2);
                  return `完成一轮代谢交换：+${fmt(a1)} ${RESOURCES[safeR1].name}、+${fmt(a2)} ${RESOURCES[safeR2].name}。`;
                }
              }
            ];
          }
        },
        {
          id: 'paleo_warm_spike',
          name: '古气候暖期突变',
          shortName: '古气候暖期',
          tag: '气候跃迁',
          desc: () => '海底甲烷水合物短暂释放引发古气候暖期跃升，水温与生化反应速率同步攀升，演化窗口骤然打开。',
          choices: (s, evo, caps) => {
            const payRes = pickUnlockedRes(s, ['dna', 'rna']);
            const permCostRes = pickUnlockedRes(s, ['protein', 'rna']);
            const safeRna = ecoAmt(caps, 'rna', 0.055, 5);
            const safeDna = ecoAmt(caps, 'dna', 0.05, 3);
            return [
              {
                label: '借暖期全速冲刺',
                tag: '60s 增益',
                summary: '60 秒内全资源总产出 +12%',
                cost: { [payRes]: ecoAmt(caps, payRes, 0.10, 5) },
                apply: () => {
                  setEcoBuff('热期跃迁 (+12%)', 'all', 1.12, 60);
                  return '顺应暖期代谢跃升：60 秒内全资源总产出 +12%。';
                }
              },
              {
                label: '演化耐热蛋白折叠',
                tag: '永久动量',
                summary: '永久总产出 +1.5% 且全上限 +2%',
                cost: { [permCostRes]: ecoAmt(caps, permCostRes, 0.08, 4) },
                apply: () => {
                  const gOk = addEcoMomentum('global', 0.015);
                  const cOk = addEcoMomentum('cap', 0.02);
                  if (!gOk && !cOk) { addResource('dna', safeDna); return `耐热适应已满，改为收集 +${fmt(safeDna)} DNA。`; }
                  return '蛋白热稳定性提升：永久总产出 +1.5%、全资源上限 +2%！';
                }
              },
              {
                label: '保守恒温稳健积累',
                tag: '零风险',
                summary: `立刻获得 +${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA`,
                cost: {},
                apply: () => {
                  addResource('rna', safeRna);
                  addResource('dna', safeDna);
                  return `稳健度过气候暖期：+${fmt(safeRna)} RNA、+${fmt(safeDna)} DNA。`;
                }
              }
            ];
          }
        }
      ];

      const ECO_EVENT_BY_ID = {};
      for (const ev of ECO_EVENTS) ECO_EVENT_BY_ID[ev.id] = ev;

      let ecoEventModalOpen = false;
      let ecoModalChoicesCache = null;

      function getActiveEcoEventDef() {
        return (state.ecoEvent && ECO_EVENT_BY_ID[state.ecoEvent.id]) || null;
      }

      function renderEcoEventPill() {
        const pill = document.getElementById('btnEcoEvent');
        if (!pill) return;
        const ev = getActiveEcoEventDef();
        if (!ev || !state.ecoEvent) {
          pill.classList.add('hidden');
          return;
        }
        pill.classList.remove('hidden');
        const titleEl = document.getElementById('ecoEventPillTitle');
        const timerEl = document.getElementById('ecoEventPillTimer');
        const rem = Math.max(0, Math.ceil(state.ecoEvent.remainingSec || 0));
        if (titleEl && titleEl.textContent !== ev.shortName) titleEl.textContent = ev.shortName;
        if (timerEl) timerEl.textContent = `${rem}s`;
        pill.setAttribute('data-tip-title', `${ev.name}（${ev.tag}）`);
        pill.setAttribute('data-tip-body', ev.desc(getEvoStage(), isLandSeason(getEvoStage(), getSceneInfo())));
        pill.setAttribute('data-tip-effect', `点击打开抉择面板 · 剩余 ${rem} 秒`);

        if (ecoEventModalOpen) {
          const mt = document.getElementById('ecoEventModalTimer');
          if (mt) mt.textContent = `剩余 ${rem}s`;
          // 同步刷新各选项可负担状态
          const box = document.getElementById('ecoEventChoices');
          if (box && Array.isArray(ecoModalChoicesCache)) {
            ecoModalChoicesCache.forEach((ch, idx) => {
              const btn = box.querySelector(`[data-eco-choice="${idx}"]`);
              if (btn) btn.disabled = !canAfford(ch.cost || {});
            });
          }
        }
      }

      function triggerEcoEvent(forcedId = null) {
        let ev = forcedId ? ECO_EVENT_BY_ID[forcedId] : null;
        if (!ev) {
          const hist = Array.isArray(state.ecoHistory) ? state.ecoHistory : [];
          const recent = new Set(hist.slice(-3));
          const pool = ECO_EVENTS.filter(e => !recent.has(e.id));
          const list = pool.length ? pool : ECO_EVENTS;
          ev = list[Math.floor(Math.random() * list.length)];
        }
        if (!ev) return null;
        state.ecoEvent = { id: ev.id, remainingSec: ECO_EVENT_DURATION };
        state.ecoEventCooldown = nextEcoCooldown();
        if (!Array.isArray(state.ecoHistory)) state.ecoHistory = [];
        state.ecoHistory.push(ev.id);
        if (state.ecoHistory.length > 12) state.ecoHistory.shift();
        AudioFX.tap(660, 0.06, 'sine', 0.028);
        addLog(`✨ 生态事件「${ev.name}」出现，点击画布顶栏胶囊即可做出演化抉择。`, 'info');
        renderEcoEventPill();
        return ev;
      }

      function openEcoEventModal() {
        const ev = getActiveEcoEventDef();
        const modal = document.getElementById('ecoEventModal');
        if (!ev || !modal) return;
        hideFloatingTip(true);
        const evo = getEvoStage();
        const land = isLandSeason(evo, getSceneInfo());
        const caps = getCaps();
        const choices = ev.choices(state, evo, caps);
        ecoModalChoicesCache = choices;

        const tagEl = document.getElementById('ecoEventTag');
        const titleEl = document.getElementById('ecoEventTitle');
        const descEl = document.getElementById('ecoEventDesc');
        const timerEl = document.getElementById('ecoEventModalTimer');
        const box = document.getElementById('ecoEventChoices');

        if (tagEl) tagEl.textContent = ev.tag;
        if (titleEl) titleEl.textContent = ev.name;
        if (descEl) descEl.textContent = ev.desc(evo, land);
        if (timerEl) timerEl.textContent = `剩余 ${Math.max(0, Math.ceil(state.ecoEvent.remainingSec || 0))}s`;
        if (box) {
          box.innerHTML = choices.map((ch, idx) => {
            const hasCost = ch.cost && Object.keys(ch.cost).length > 0;
            const ok = canAfford(ch.cost || {});
            return `
              <button type="button" data-eco-choice="${idx}" class="sf-event-option" ${ok ? '' : 'disabled'}>
                <div class="flex items-center justify-between gap-2 pointer-events-none">
                  <span class="text-sm font-bold text-stone-900">${ch.label}</span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-semibold shrink-0">${ch.tag}</span>
                </div>
                <div class="text-xs font-semibold text-teal-800 mt-1 pointer-events-none">${ch.summary}</div>
                <div class="text-xs mono mt-1 text-stone-600 pointer-events-none">${hasCost ? `消耗：${formatInlineCost(ch.cost)}` : '<span class="text-emerald-800 font-semibold">无需消耗</span>'}</div>
              </button>
            `;
          }).join('');
        }
        ecoEventModalOpen = true;
        modal.classList.remove('hidden');
        modal.classList.add('flex');
      }

      function closeEcoEventModal() {
        const modal = document.getElementById('ecoEventModal');
        ecoEventModalOpen = false;
        if (modal) {
          modal.classList.add('hidden');
          modal.classList.remove('flex');
        }
      }

      function resolveEcoEvent(choiceIdx) {
        const ev = getActiveEcoEventDef();
        if (!ev || !state.ecoEvent) return false;
        const evo = getEvoStage();
        const caps = getCaps();
        const choices = Array.isArray(ecoModalChoicesCache) ? ecoModalChoicesCache : ev.choices(state, evo, caps);
        const ch = choices[choiceIdx];
        if (!ch) return false;
        if (ch.cost && Object.keys(ch.cost).length && !canAfford(ch.cost)) {
          showToast('当前资源不足以执行此选项');
          return false;
        }
        if (ch.cost && Object.keys(ch.cost).length) payCost(ch.cost);
        const msg = ch.apply(state, caps) || `完成「${ev.name}」抉择。`;
        state.ecoEvent = null;
        state.ecoEventCooldown = nextEcoCooldown();
        ecoModalChoicesCache = null;
        closeEcoEventModal();
        AudioFX.chord();
        heroBurst('#fde047', 12);
        addLog(`🌿 [${ev.name}] ${msg}`, 'milestone');
        showToast(msg);
        renderEcoEventPill();
        refreshFastUI();
        return true;
      }

      function tickEcoEvent(dt) {
        if (state.ecoBuff && state.ecoBuff.remainingSec > 0) {
          state.ecoBuff.remainingSec -= dt;
          if (state.ecoBuff.remainingSec <= 0) state.ecoBuff = null;
        }
        if (state.ecoEvent) {
          // 玩家正在阅读弹窗时暂缓消散倒计时，关闭后再继续计时
          if (!ecoEventModalOpen) {
            state.ecoEvent.remainingSec -= dt;
            if (state.ecoEvent.remainingSec <= 0) {
              state.ecoEvent = null;
              state.ecoEventCooldown = nextEcoCooldown();
              ecoModalChoicesCache = null;
              renderEcoEventPill();
            }
          }
          return;
        }
        if (state.activeCrisis) return; // 危机期间不叠加弹窗胶囊
        if (typeof state.ecoEventCooldown !== 'number' || !isFinite(state.ecoEventCooldown)) {
          state.ecoEventCooldown = nextEcoCooldown();
        }
        state.ecoEventCooldown -= dt;
        if (state.ecoEventCooldown <= 0) {
          triggerEcoEvent();
        }
      }

      /* =====================================================================
       * STAGE-ADAPTED VIEWPORT ENCOUNTERS & FLOATING BOONS（分阶段视窗遭遇与机缘）
       * ===================================================================== */
      const ENCOUNTERS = {
        phage: {
          id: 'phage', kind: 'threat',
          name: '红晶噬菌体', shortName: '病毒', tag: '威胁',
          badgeVerb: '病毒', drainLabel: '病毒偷取',
          sprite: 'phage', fallbackSprite: null, w: 36, h: 42, scale: 1,
          hp: 3, duration: 0, drainPct: 0.18,
          lootRes: ['rna', 'dna'],
          hitColor: '#e11d48', hitMsg: '击中病毒', winMsg: '消灭病毒', autoMsg: '自动杀毒',
          desc: '红晶噬菌体正偷吸你的 RNA 和 DNA！',
          appearLog: '红晶噬菌体侵入浅海！点击病毒击退，或升级「溶酶体」自动消灭。'
        },

        // ---- 海洋动物 · 天敌 ----
        anomalocaris: {
          id: 'anomalocaris', kind: 'threat',
          name: '奇虾', shortName: '奇虾', tag: '海生天敌',
          badgeVerb: '奇虾 · 驱赶', drainLabel: '奇虾袭扰',
          sprite: 'anomalocaris', fallbackSprite: null, w: 46, h: 32, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '击退奇虾', winMsg: '赶跑奇虾', autoMsg: '护体反击',
          desc: '寒武纪的巨型海洋捕食者正在逼近，搅乱你的觅食与生长。',
          appearLog: '一头奇虾游入海域袭扰！点击画面驱赶它，反抢蛋白质与生物质。'
        },
        nautiloid: {
          id: 'nautiloid', kind: 'threat',
          name: '巨型直壳鹦鹉螺', shortName: '直壳巨螺', tag: '礁海天敌',
          badgeVerb: '巨螺 · 驱赶', drainLabel: '巨螺袭扰',
          sprite: 'nautiloid', fallbackSprite: null, w: 42, h: 32, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '击中巨螺', winMsg: '逼退巨螺', autoMsg: '护体反击',
          desc: '顶着尖长外壳的远古巨螺盯上了这片礁海，正在干扰捕食。',
          appearLog: '一只巨型直壳鹦鹉螺游近礁海！点击将其赶走，收获额外蛋白与生物质。'
        },
        enc_eurypterid: {
          id: 'enc_eurypterid', kind: 'threat',
          name: '广翅鲎（海蝎）', shortName: '海蝎', tag: '浅海天敌',
          badgeVerb: '海蝎 · 驱赶', drainLabel: '海蝎袭扰',
          sprite: 'enc_eurypterid', fallbackSprite: null, w: 44, h: 32, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#e11d48', hitMsg: '击退海蝎', winMsg: '击溃海蝎', autoMsg: '护体反击',
          desc: '挥舞大钳的远古海蝎潜伏过来，抢占你的领地与养分。',
          appearLog: '广翅鲎（海蝎）闯入浅海领地！点击反击驱离，缴获丰厚蛋白质。'
        },
        enc_shark_early: {
          id: 'enc_shark_early', kind: 'threat',
          name: '古鲨', shortName: '古鲨', tag: '海域天敌',
          badgeVerb: '古鲨 · 驱赶', drainLabel: '古鲨袭扰',
          sprite: 'enc_shark_early', fallbackSprite: null, w: 46, h: 30, scale: 1,
          hp: 5, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#e11d48', hitMsg: '击中古鲨', winMsg: '赶走古鲨', autoMsg: '护体反击',
          desc: '敏捷的远古鲨鱼在附近盘旋，压迫你的活动空间。',
          appearLog: '一头古鲨游入近海！点击驱赶反击，赢取大量蛋白与生物质。'
        },

        // ---- 海洋动物 · 猎物 ----
        trilobite: {
          id: 'trilobite', kind: 'prey',
          name: '三叶虫群', shortName: '三叶虫', tag: '猎物',
          badgeVerb: '发现猎物 · 捕猎', pillLabel: '发现三叶虫 · 点击捕猎',
          sprite: 'trilobite', fallbackSprite: null, w: 34, h: 24, scale: 1,
          hp: 3, duration: 25, drainPct: 0,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#f59e0b', hitMsg: '追捕三叶虫', winMsg: '捕获三叶虫', autoMsg: '自动捕猎',
          desc: '一群肥美的三叶虫正从砂底爬过，趁它们溜走前点击追捕！',
          appearLog: '发现三叶虫群经过！快点击画面追捕，收获丰厚蛋白质与生物质。'
        },
        tangfish: {
          id: 'tangfish', kind: 'prey',
          name: '巡游鱼群', shortName: '鱼群', tag: '猎物',
          badgeVerb: '发现鱼群 · 捕猎', pillLabel: '发现鱼群 · 点击捕猎',
          sprite: 'tangfish', fallbackSprite: 'clownfish', w: 36, h: 24, scale: 1,
          hp: 3, duration: 24, drainPct: 0,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#f59e0b', hitMsg: '围捕鱼群', winMsg: '捕获鱼群', autoMsg: '自动捕猎',
          desc: '一大群鲜活古鱼游过附近水域，抓住就能大补一顿！',
          appearLog: '巡游鱼群游入视野！点击追捕可获得大量蛋白质、生物质与 ATP。'
        },
        enc_crab_prey: {
          id: 'enc_crab_prey', kind: 'prey',
          name: '小蟹与贝群', shortName: '小蟹群', tag: '猎物',
          badgeVerb: '发现蟹贝 · 捕猎', pillLabel: '发现蟹贝 · 点击捕猎',
          sprite: 'enc_crab_prey', fallbackSprite: null, w: 34, h: 26, scale: 1,
          hp: 3, duration: 26, drainPct: 0,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#f59e0b', hitMsg: '夹捕小蟹', winMsg: '满载而归', autoMsg: '自动捕猎',
          desc: '礁石缝里爬出一群肥嫩的小蟹和贝类，是难得的好口粮。',
          appearLog: '礁石旁冒出一群小蟹与贝类！点击捕猎收获满满的蛋白与生物质。'
        },

        // ---- 陆地动物 · 天敌与猎物 ----
        enc_arthropleura: {
          id: 'enc_arthropleura', kind: 'threat',
          name: '巨型掠食节肢', shortName: '巨节肢', tag: '沼泽天敌',
          badgeVerb: '巨节肢 · 驱赶', drainLabel: '巨节肢袭扰',
          sprite: 'enc_arthropleura', fallbackSprite: null, w: 46, h: 30, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '击退巨节肢', winMsg: '赶跑巨节肢', autoMsg: '爪牙反击',
          desc: '高氧沼泽里的巨型多足掠食者逼近领地，干扰你的采食。',
          appearLog: '一头巨型掠食节肢爬进领地！点击反击驱赶，夺取蛋白质与生物质。'
        },
        enc_raptor: {
          id: 'enc_raptor', kind: 'threat',
          name: '掠食恐龙', shortName: '掠食龙', tag: '陆地天敌',
          badgeVerb: '掠食龙 · 驱赶', drainLabel: '掠食龙袭扰',
          sprite: 'enc_raptor', fallbackSprite: null, w: 44, h: 36, scale: 1,
          hp: 5, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '逼退掠食龙', winMsg: '击退掠食龙', autoMsg: '爪牙反击',
          desc: '凶猛的肉食恐龙正虎视眈眈逼近，压制了族群的活动。',
          appearLog: '一头掠食恐龙闯入林地！点击将其击退，缴获丰厚生物质与蛋白。'
        },
        enc_hyena: {
          id: 'enc_hyena', kind: 'threat',
          name: '古鬣狗', shortName: '古鬣狗', tag: '草原天敌',
          badgeVerb: '古鬣狗 · 驱赶', drainLabel: '古鬣狗袭扰',
          sprite: 'enc_hyena', fallbackSprite: null, w: 44, h: 34, scale: 1,
          hp: 5, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '喝退古鬣狗', winMsg: '赶跑古鬣狗', autoMsg: '爪牙反击',
          desc: '游荡的古鬣狗盯上了你的食物，正在营地边不断骚扰。',
          appearLog: '一头古鬣狗闯进领地！点击将其赶走，获得额外蛋白与生物质。'
        },
        enc_dragonfly: {
          id: 'enc_dragonfly', kind: 'prey',
          name: '巨脉蜻蜓', shortName: '古飞虫', tag: '猎物',
          badgeVerb: '发现飞虫 · 捕猎', pillLabel: '发现古飞虫 · 点击捕猎',
          sprite: 'enc_dragonfly', fallbackSprite: null, w: 38, h: 28, scale: 1,
          hp: 3, duration: 24, drainPct: 0,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#f59e0b', hitMsg: '扑击飞虫', winMsg: '捕到巨蜻蜓', autoMsg: '自动捕猎',
          desc: '一只巴掌大的远古巨脉蜻蜓在低空盘旋，快点击抓住它！',
          appearLog: '一只巨脉蜻蜓飞过低空！快点击捕猎，获取蛋白质与生物质。'
        },
        enc_gazelle: {
          id: 'enc_gazelle', kind: 'prey',
          name: '林间小兽', shortName: '小兽', tag: '猎物',
          badgeVerb: '发现猎物 · 捕猎', pillLabel: '发现猎物 · 点击捕猎',
          sprite: 'enc_gazelle', fallbackSprite: null, w: 40, h: 32, scale: 1,
          hp: 3, duration: 25, drainPct: 0,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#f59e0b', hitMsg: '追赶猎物', winMsg: '狩猎丰收', autoMsg: '自动捕猎',
          desc: '一只敏捷的林间小兽正在草丛边觅食，快趁它惊跑前狩猎！',
          appearLog: '草丛边出现一只林间小兽！点击追捕可赢取丰厚的蛋白与生物质。'
        },

        // ---- 植物 · 虫害、捕虫与养分良机 ----
        enc_urchin: {
          id: 'enc_urchin', kind: 'threat',
          name: '啃藻海胆群', shortName: '海胆群', tag: '啃藻威胁',
          badgeVerb: '海胆 · 驱散', drainLabel: '海胆啃藻',
          sprite: 'enc_urchin', fallbackSprite: null, w: 36, h: 32, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['biomass', 'protein', 'atp'],
          hitColor: '#e11d48', hitMsg: '分泌苦碱', winMsg: '驱散海胆', autoMsg: '苦碱驱敌',
          desc: '一群饥饿的海胆爬上固着器啃咬藻叶，拖慢了生长速度！',
          appearLog: '啃藻海胆群爬上了巨藻根部！点击分泌苦碱驱散，回收养分。'
        },
        enc_upwelling_fish: {
          id: 'enc_upwelling_fish', kind: 'prey',
          name: '富矿上升流鱼群', shortName: '上升流鱼群', tag: '养分良机',
          badgeVerb: '鱼群过境 · 吸收', pillLabel: '上升流养分 · 点击吸收',
          sprite: 'tangfish', fallbackSprite: 'clownfish', w: 36, h: 24, scale: 1,
          hp: 3, duration: 25, drainPct: 0,
          lootRes: ['biomass', 'atp', 'rna'],
          hitColor: '#10b981', hitMsg: '吸收养分', winMsg: '养分丰收', autoMsg: '叶片自吸',
          desc: '顺着富含矿物的上升流游来一群鱼，带来充沛的氮磷养分！',
          appearLog: '富含矿物的上升流鱼群经过藻林！点击趁机吸收额外生物质与 ATP。'
        },
        enc_beetle_pest: {
          id: 'enc_beetle_pest', kind: 'threat',
          name: '啃叶虫群', shortName: '啃叶虫', tag: '虫害威胁',
          badgeVerb: '啃叶虫 · 驱虫', drainLabel: '啃叶虫啃咬',
          sprite: 'enc_beetle_pest', fallbackSprite: null, w: 38, h: 30, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['biomass', 'protein', 'dna'],
          hitColor: '#e11d48', hitMsg: '分泌苦碱', winMsg: '驱散虫群', autoMsg: '棘刺驱虫',
          desc: '一群啃叶虫落到枝叶上啃咬汁液，快点击分泌苦碱把它们赶跑！',
          appearLog: '啃叶虫群飞落枝叶开始啃咬！点击分泌苦碱驱虫，并吸收残余养分。'
        },
        enc_flytrap_bug: {
          id: 'enc_flytrap_bug', kind: 'prey',
          name: '路过飞虫', shortName: '飞虫', tag: '捕虫良机',
          badgeVerb: '合拢捕虫夹', pillLabel: '飞虫靠近 · 点击夹捕',
          sprite: 'enc_dragonfly', fallbackSprite: null, w: 38, h: 28, scale: 1,
          hp: 3, duration: 24, drainPct: 0,
          lootRes: ['protein', 'biomass', 'atp'],
          hitColor: '#f59e0b', hitMsg: '合拢捕虫夹', winMsg: '夹捕成功', autoMsg: '捕虫夹自捕',
          desc: '一只肥美的飞虫正被蜜香吸引靠近捕虫夹，快点击合拢抓下它！',
          appearLog: '一只飞虫靠近捕虫夹！快点击合拢夹捕，消化出丰厚的蛋白质与生物质。'
        },
        enc_leaf_litter: {
          id: 'enc_leaf_litter', kind: 'decomp',
          name: '林下腐叶堆', shortName: '腐叶堆', tag: '养分良机',
          badgeVerb: '腐叶堆 · 吸收', pillLabel: '林下腐叶 · 点击吸收',
          sprite: 'enc_deadlog', fallbackSprite: null, w: 42, h: 28, scale: 1,
          hp: 3, duration: 26, drainPct: 0,
          lootRes: ['biomass', 'protein', 'atp'],
          hitColor: '#10b981', hitMsg: '扎根吸收', winMsg: '吸尽肥力', autoMsg: '根系吸收',
          desc: '风吹落了一堆富含矿物质的湿润腐叶，伸出根须就能大口吸收！',
          appearLog: '根旁聚起一堆肥沃的林下腐叶！点击扎根吸收生物质与蛋白质。'
        },

        // ---- 真菌 · 分解良机与竞争威胁 ----
        enc_deadlog: {
          id: 'enc_deadlog', kind: 'decomp',
          name: '新倒枯木与残骸', shortName: '枯木残骸', tag: '分解良机',
          badgeVerb: '枯木残骸 · 分解', pillLabel: '枯木残骸 · 点击分解',
          sprite: 'enc_deadlog', fallbackSprite: null, w: 44, h: 30, scale: 1,
          hp: 3, duration: 27, drainPct: 0,
          lootRes: ['biomass', 'protein', 'atp'],
          hitColor: '#d97706', hitMsg: '分泌分解酶', winMsg: '彻底分解', autoMsg: '菌丝分解',
          desc: '一截湿润的新倒枯木与生物残骸落在附近，点击分解能收获大量养分！',
          appearLog: '附近倒下一截新鲜枯木与残骸！点击分泌分解酶，收获丰厚生物质与蛋白。'
        },
        enc_mold_rival: {
          id: 'enc_mold_rival', kind: 'threat',
          name: '竞争霉菌团', shortName: '竞争霉菌', tag: '领地威胁',
          badgeVerb: '竞争霉菌 · 抑菌', drainLabel: '竞争霉菌',
          sprite: 'enc_mold_rival', fallbackSprite: null, w: 38, h: 32, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['biomass', 'dna', 'protein'],
          hitColor: '#e11d48', hitMsg: '释放抗菌素', winMsg: '吞并霉菌', autoMsg: '抗菌护网',
          desc: '一团外来竞争霉菌蔓延到菌网边缘，正在抢夺你的土壤养分！',
          appearLog: '竞争霉菌团入侵领地抢夺养分！点击释放抗菌素清除并反吸生物质。'
        },
        enc_fungus_gnat: {
          id: 'enc_fungus_gnat', kind: 'threat',
          name: '食菌虫', shortName: '食菌虫', tag: '啃食威胁',
          badgeVerb: '食菌虫 · 驱虫', drainLabel: '食菌虫啃咬',
          sprite: 'enc_beetle_pest', fallbackSprite: null, w: 38, h: 30, scale: 1,
          hp: 4, duration: 0, drainPct: 0.18,
          lootRes: ['protein', 'biomass', 'dna'],
          hitColor: '#e11d48', hitMsg: '分泌驱虫液', winMsg: '驱走食菌虫', autoMsg: '抗菌护网',
          desc: '一群专吃菌丝和蘑菇的小虫钻了过来，正在啃食菌体！',
          appearLog: '食菌虫群钻进菌丝啃食！点击释放防御物质驱逐，回收蛋白质。'
        }
      };

      function getEncounterPool(evo = getEvoStage(), sceneKey = null) {
        const scKey = sceneKey || (typeof getSceneInfo === 'function' ? getSceneInfo().key : DEFAULT_SCENE);
        if (!evo || evo.rank < 4) {
          return [{ id: 'phage', weight: 100 }];
        }
        const k = evo.kingdom || 'animal';
        const age = state.ageMa || 0;
        if (k === 'plant') {
          if (evo.habitat === 'water' || scKey === 'map_kelp_forest' || evo.speciesId === 'laminarian') {
            return [
              { id: 'enc_urchin', weight: 45 },
              { id: 'enc_upwelling_fish', weight: 55 }
            ];
          }
          if (isFlytrapRoute(state, evo)) {
            return [
              { id: 'enc_flytrap_bug', weight: 65 },
              { id: 'enc_beetle_pest', weight: 35 }
            ];
          }
          return [
            { id: 'enc_leaf_litter', weight: 55 },
            { id: 'enc_beetle_pest', weight: 45 }
          ];
        }
        if (k === 'fungi') {
          return [
            { id: 'enc_deadlog', weight: 65 },
            { id: 'enc_mold_rival', weight: 23 },
            { id: 'enc_fungus_gnat', weight: 12 }
          ];
        }
        // Animal kingdom
        const scLayout = typeof getMapLayout === 'function' ? getMapLayout(scKey) : null;
        const isOcean = evo.habitat === 'water' || (scLayout && scLayout.view === 'underwater');
        if (isOcean) {
          if (scKey === 'map_ep4_cambrian' || age > 495) {
            return [
              { id: 'anomalocaris', weight: 40 },
              { id: 'trilobite', weight: 36 },
              { id: 'tangfish', weight: 24 }
            ];
          }
          if (scKey === 'map_ord_cephalopod_reef' || scKey === 'map_crisis_ord_ice' || age > 420) {
            return [
              { id: 'nautiloid', weight: 22 },
              { id: 'enc_eurypterid', weight: 18 },
              { id: 'trilobite', weight: 30 },
              { id: 'tangfish', weight: 30 }
            ];
          }
          return [
            { id: 'enc_shark_early', weight: 24 },
            { id: 'enc_eurypterid', weight: 16 },
            { id: 'enc_crab_prey', weight: 32 },
            { id: 'tangfish', weight: 28 }
          ];
        }
        // Animal · Land
        if (scKey === 'map_sil_tidal' || scKey === 'map_early_land' || scKey === 'map_carb_swamp' || age > 295) {
          return [
            { id: 'enc_arthropleura', weight: 40 },
            { id: 'enc_dragonfly', weight: 60 }
          ];
        }
        if (scKey === 'map_perm_basin' || scKey === 'map_meso_forest' || scKey === 'map_crisis_permian' || scKey === 'map_crisis_impact' || age > 65) {
          return [
            { id: 'enc_raptor', weight: 40 },
            { id: 'enc_gazelle', weight: 38 },
            { id: 'enc_dragonfly', weight: 22 }
          ];
        }
        return [
          { id: 'enc_hyena', weight: 40 },
          { id: 'enc_gazelle', weight: 42 },
          { id: 'enc_dragonfly', weight: 18 }
        ];
      }

      function getEncounterStageKey(evo = getEvoStage(), sceneKey = null) {
        const scKey = sceneKey || (typeof getSceneInfo === 'function' ? getSceneInfo().key : DEFAULT_SCENE);
        return `${evo.rank < 4 ? 'cell' : 'multi'}|${evo.kingdom || 'none'}|${evo.habitat || 'water'}|${isFlytrapRoute(state, evo) ? 'ft' : 'n'}|${scKey}`;
      }

      function getActiveEncounter() {
        return ENCOUNTERS[predator.id] || ENCOUNTERS.phage;
      }

      function getVesicleTheme(evo = getEvoStage(), sceneInfo = null) {
        const sc = sceneInfo || (typeof getSceneInfo === 'function' ? getSceneInfo() : null);
        const isLand = isLandSeason(evo, sc);
        if (!evo || evo.rank < 4) {
          return {
            name: '金色营养泡', tag: '限时奖励', shape: 'pearl',
            desc: '顺着水流漂过的营养囊泡，别让它溜走。',
            inspectMeta: '点击拾取：拿一笔 RNA/DNA，并加速 12 秒（×1.15）！',
            logVerb: '捡到金色营养泡', buffName: '营养加速 ×1.15',
            hi: '#fef9c3', mid: '#fbbf24', lo: '#d97706', border: '#451a03', spark: '#fef08a', light: 'rgba(254, 240, 138, 0.40)'
          };
        }
        if (evo.kingdom === 'fungi') {
          return {
            name: '腐殖营养团', tag: '林下机缘', shape: 'spore',
            desc: '潮湿土壤里凝结出的肥厚腐殖营养团，趁它散掉前快吸收！',
            inspectMeta: '点击吸收：获得一笔遗传与生长养分，加速 12 秒（×1.15）！',
            logVerb: '吸收腐殖营养团', buffName: '养分丰沛 ×1.15',
            hi: '#fef3c7', mid: '#e7c27d', lo: '#a16207', border: '#451a03', spark: '#fde68a', light: 'rgba(253, 230, 138, 0.38)'
          };
        }
        if (evo.kingdom === 'plant' && isLand) {
          return {
            name: '肥沃阳光露珠', tag: '阳光机缘', shape: 'sunmote',
            desc: '落满温暖阳光与矿质的晨露，点一下马上补足养分！',
            inspectMeta: '点击汲取：获得一笔养分，光合生长加速 12 秒（×1.15）！',
            logVerb: '汲取肥沃阳光露珠', buffName: '日照丰盈 ×1.15',
            hi: '#fef9c3', mid: '#a3e635', lo: '#15803d', border: '#052e16', spark: '#fef08a', light: 'rgba(217, 249, 157, 0.40)'
          };
        }
        if (!isLand) {
          return {
            name: '富营养浮游群', tag: '海域机缘', shape: 'plankton',
            desc: '随洋流漂来的金青色浮游生物群，鲜美又顶饱！',
            inspectMeta: '点击捕食：拿一笔养分，并获得 12 秒产出 ×1.15！',
            logVerb: '捕食富营养浮游群', buffName: '洋流丰收 ×1.15',
            hi: '#ecfeff', mid: '#38bdf8', lo: '#0284c7', border: '#0c4a6e', spark: '#fef08a', light: 'rgba(125, 211, 252, 0.40)'
          };
        }
        return {
          name: '成熟野果', tag: '野外机缘', shape: 'berry',
          desc: '林野间刚熟透的香甜野果与蜜团，快趁小兽发现前采走！',
          inspectMeta: '点击采集：补足养分，并触发 12 秒精力充沛 ×1.15！',
          logVerb: '采到成熟野果', buffName: '精力充沛 ×1.15',
          hi: '#fef08a', mid: '#fb923c', lo: '#c2410c', border: '#431407', spark: '#fde68a', light: 'rgba(251, 191, 36, 0.40)'
        };
      }

      /* =====================================================================
       * 2. CHIPTUNE / ORGANIC SYNTH AUDIO ENGINE
       * ===================================================================== */
      const AudioFX = {
        ctx: null,
        muted: false,
        ensure() {
          if (this.muted) return null;
          if (!this.ctx) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (Ctx) this.ctx = new Ctx();
          }
          if (this.ctx && this.ctx.state === 'suspended') this.ctx.resume().catch(() => {});
          return this.ctx;
        },
        tap(freq = 440, dur = 0.055, type = 'triangle', vol = 0.04) {
          const ctx = this.ensure();
          if (!ctx) return;
          const t = ctx.currentTime;
          const osc = ctx.createOscillator();
          const g = ctx.createGain();
          osc.type = type;
          osc.frequency.setValueAtTime(freq, t);
          osc.frequency.exponentialRampToValueAtTime(freq * 1.16, t + dur);
          g.gain.setValueAtTime(vol, t);
          g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
          osc.connect(g);
          g.connect(ctx.destination);
          osc.start(t);
          osc.stop(t + dur);
        },
        chord() {
          [392, 493.88, 587.33, 783.99].forEach((f, i) => {
            setTimeout(() => this.tap(f, 0.16, 'triangle', 0.042), i * 55);
          });
        },
        alert() {
          [330, 261.63].forEach((f, i) => {
            setTimeout(() => this.tap(f, 0.16, 'square', 0.025), i * 110);
          });
        }
      };

      /* =====================================================================
       * 3. GAME STATE, DETERMINISTIC FORMULAS & OFFLINE CATCH-UP
       * ===================================================================== */
      function createDefaultStructures() {
        const map = {};
        for (const d of STRUCTURES) map[d.id] = 0;
        // 兼容旧版 v5 存档字段（隐藏保留，不再出现在建造面板）
        map.colony = 0;
        map.neural = 0;
        return map;
      }

      function createDefaultState() {
        return {
          version: SAVE_VERSION,
          ageMa: 4000.0,
          seasonTimer: 0,
          seasonIdx: 0,
          paused: false,
          speed: 1,
          buyMult: 1,
          queueMode: false,
          lastSavedAt: Date.now(),
          resources: { rna: 0, dna: 0, protein: 0, atp: 0, biomass: 0 },
          unlockedRes: { rna: true, dna: true, protein: false, atp: false, biomass: false },
          structures: createDefaultStructures(),
          techs: {},          // 走过的进化节点（EVO_NODES 的 id，含分岔选项）
          evoPath: [],        // 走过的顺序（用于名字修饰、日志、P1 物种判定）
          activeCrisis: null,
          resolvedCrises: {},
          selectedTechId: 'lipid_vesicle',
          geneAlloc: { replication: 0, synthesis: 0, bioenergy: 0 },
          queue: [],
          treeMode: 'all',
          selectedGenusFilter: 'all',
          inspectedSpeciesId: null,
          selectedSpeciesId: null,
          selectedHabitatId: 'valley',
          traits: { metabolism: 'omnivore', habitat: 'valley', social: 'curious' },
          speciesFinalized: null,
          era0Result: null,
          activeBuff: null,
          ecoEvent: null,
          ecoEventCooldown: 115,
          ecoHistory: [],
          ecoMomentum: { global: 0, cap: 0, rna: 0, dna: 0, protein: 0, atp: 0, biomass: 0 },
          ecoBuff: null,
          lastSceneKey: DEFAULT_SCENE,              // 上次显示的场景（刷新后不重复播报）
          seenScenes: { [DEFAULT_SCENE]: true },    // 进入过的场景
          logFilter: 'all',
          logs: [
            { time: '40.0亿年前', type: 'milestone', text: '生命在温暖浅海萌芽。点击画面里的「热泉」或左侧按钮采集 RNA；点中央细胞可以放大看里面。' }
          ]
        };
      }

      let state = createDefaultState();
      let heldModifierMult = null;
      let holdQKey = false;
      let activeTab = 'evolve';
      let hoveredTarget = null; // Live hover target for dynamic inspector refresh!
      const historySeries = { rna: [], dna: [], protein: [], atp: [], biomass: [] };

      // Interactive 2.5D Pixel Diorama Entities (416 x 234 native world pixel space)
      let predator = {
        active: false, id: 'phage', kind: 'threat',
        x: 260, y: 120, vx: 0, vy: 0,
        hp: 3, maxHp: 3, ttl: 0, maxTtl: 0,
        flipX: false, moveTimer: 0, stageKey: '', forced: false,
        cooldown: 24, autoTimer: 0, hitFlash: 0
      };
      let vesicle = { active: false, x: 170, y: 138, vx: 6, vy: 0, cooldown: 10 };
      let cellRecoil = 0;
      let pixelFXParticles = []; // Click burst pixel particles & bubbles

      function fmt(n) {
        if (!isFinite(n)) return '0';
        if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(2) + 'M';
        if (Math.abs(n) >= 1e4) return (n / 1e3).toFixed(1) + 'K';
        if (Math.abs(n) >= 100) return Math.floor(n).toString();
        if (Math.abs(n) >= 10) return n.toFixed(1);
        return n.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
      }

      let previewSpecies3D = false;

      // 物种由路线最后一步（叶子节点）决定；已确认的以确认时为准
      function getLeafSpeciesId(s = state) {
        for (const n of EVO_NODES) {
          if (n.isLeaf && n.species && s.techs[n.id]) return n.species;
        }
        return null;
      }

      function getSpeciesDef(id) {
        return SPECIES_CATALOG.find(x => x.id === id) || null;
      }

      function getGenusDef(id) {
        return GENERA.find(g => g.id === id) || null;
      }

      function getActiveSpeciesDef() {
        const sid = (state.speciesFinalized && state.speciesFinalized.speciesId) || getLeafSpeciesId();
        return getSpeciesDef(sid);
      }

      // 物种还没定下来时返回一个空类群（没有任何加成）
      const NO_GENUS = { id: 'none', name: '未定', shortName: '未定', latin: '', badgeCls: 'bg-stone-100 text-stone-700 border-stone-300', era0Fx: {}, era0Desc: '物种定下来后生效', sharedTrait: { name: '—', desc: '' } };
      function getActiveGenusDef() {
        const sp = getActiveSpeciesDef();
        return (sp && getGenusDef(sp.genusId)) || NO_GENUS;
      }

      // 类群的进化期加成（GENERA[].era0Fx）：没有这项 = 1
      function genusFx(key) {
        const fx = getActiveGenusDef().era0Fx || {};
        return fx[key] != null ? fx[key] : 1;
      }

      function getMaxQueue() {
        const sp = getActiveSpeciesDef();
        return (5 + evoEffect('queue') + ((sp && sp.queueBonus) || 0)) * pQueueMult();
      }

      function getEffectiveMult() {
        return heldModifierMult || state.buyMult;
      }

      function getTotalGenePoints() {
        let total = 0;
        for (const d of STRUCTURES) {
          if (d.genePts) total += (state.structures[d.id] || 0) * d.genePts;
        }
        return total;
      }

      function getDefenseLevel() {
        let lv = 0;
        for (const d of STRUCTURES) {
          if (d.defenseLv) lv += (state.structures[d.id] || 0) * d.defenseLv;
        }
        return lv;
      }

      function getLootStructBonus(encKind = 'threat') {
        let bonus = 1;
        for (const d of STRUCTURES) {
          const cnt = state.structures[d.id] || 0;
          if (!cnt) continue;
          if (d.lootPct) bonus += cnt * d.lootPct;
          if (encKind === 'decomp' && d.decompLootPct) bonus += cnt * d.decompLootPct;
        }
        return bonus;
      }

      function getUsedGenePoints() {
        const g = state.geneAlloc;
        return (g.replication || 0) + (g.synthesis || 0) + (g.bioenergy || 0);
      }

      // 兼容旧调用：分岔选项现在也是进化节点
      function hasMut(id) {
        return isNodeTaken(id);
      }

      function getParasiteDrainPct() {
        const enc = predator.active ? getActiveEncounter() : null;
        let pct = (enc && typeof enc.drainPct === 'number') ? enc.drainPct : 0.18;
        if (pct <= 0) return 0;
        pct *= evoEffect('drain');
        for (const d of STRUCTURES) {
          if (d.drainMult) {
            const cnt = state.structures[d.id] || 0;
            if (cnt > 0) pct *= Math.pow(d.drainMult, Math.min(6, cnt));
          }
        }
        return Math.max(0.03, pct);
      }

      function getParasiteDrainFactor() {
        if (!predator.active) return 1;
        const enc = getActiveEncounter();
        if (!enc || enc.kind !== 'threat' || !(enc.drainPct > 0)) return 1;
        const basePenalty = getParasiteDrainPct();
        const repShield = genusFx('drain');
        return 1 - basePenalty * repShield;
      }

      function getGlobalMultiplier() {
        let m = 1;
        const gId = getActiveGenusDef().id;
        const flagRate = gId === 'avian' ? 0.046 : 0.04;
        const neurRate = gId === 'humanoid' ? 0.056 : 0.05;
        // Tier 1 / Tier 2 / Tier 3 全部结构的 globalPct 合并为单一加法池，杜绝三阶连乘雪球
        let totalStructGlobalPct = 0;
        for (const d of STRUCTURES) {
          const cnt = state.structures[d.id] || 0;
          if (!cnt || !d.globalPct) continue;
          let rate = d.globalPct;
          if (d.id === 'flagellum') rate = flagRate;
          if ((d.id === 'land_cortex' || d.id === 'sea_sonar') && gId === 'humanoid') rate *= 1.12;
          totalStructGlobalPct += cnt * rate;
        }
        // 兼容旧版 v5 存档遗留的 neural 计数（并入同一加法池）
        if ((state.structures.neural || 0) > 0) totalStructGlobalPct += state.structures.neural * neurRate;
        m *= (1 + totalStructGlobalPct);

        m *= evoEffect('global');

        // 已渡过危机改为单一加法池（每场 +6%，真菌小行星 +9%，上限 +40%）
        let crisisAdd = 0;
        for (const [cid, done] of Object.entries(state.resolvedCrises)) {
          const cd = done && getCrisisDef(cid);
          if (cd) {
            const bonus = typeof cd.rewardAdd === 'number'
              ? cd.rewardAdd
              : (cd.rewardGlobal ? Math.max(0, cd.rewardGlobal - 1) : 0);
            crisisAdd += bonus;
          }
        }
        m *= (1 + Math.min(0.40, crisisAdd));

        // 史前生态事件的微幅永久动量（上限 +8%）与限时全局增益
        const ecoGlobalMom = Math.min(ECO_MOMENTUM_CAPS.global, (state.ecoMomentum && state.ecoMomentum.global) || 0);
        if (ecoGlobalMom > 0) m *= (1 + ecoGlobalMom);
        if (state.ecoBuff && state.ecoBuff.remainingSec > 0 && state.ecoBuff.resId === 'all') m *= state.ecoBuff.mult;

        if (state.activeBuff && state.activeBuff.remainingSec > 0) m *= state.activeBuff.mult;
        m *= getParasiteDrainFactor();
        m *= pGlobalMult();
        return m;
      }

      function getCaps() {
        const bioCapMult = 1 + (state.geneAlloc.bioenergy || 0) * 0.04;
        const genusCapMult = genusFx('cap_all');
        const storeMult = pStorageMult();
        const base = {
          rna: RESOURCES.rna.baseCap,
          dna: RESOURCES.dna.baseCap,
          protein: RESOURCES.protein.baseCap,
          atp: RESOURCES.atp.baseCap,
          biomass: RESOURCES.biomass.baseCap
        };
        let structCapAll = 1;
        for (const d of STRUCTURES) {
          const cnt = state.structures[d.id] || 0;
          if (!cnt) continue;
          if (d.caps) {
            for (const [k, v] of Object.entries(d.caps)) base[k] += cnt * v * storeMult;
          }
          if (d.capAllPct) structCapAll += cnt * d.capAllPct * storeMult;
        }
        // 兼容旧版 v5 存档遗留字段
        if ((state.structures.colony || 0) > 0) {
          base.protein += state.structures.colony * 40 * storeMult;
          base.biomass += state.structures.colony * 45 * storeMult;
        }
        if ((state.structures.neural || 0) > 0) {
          base.biomass += state.structures.neural * 55 * storeMult;
        }
        const ecoCapMult = 1 + Math.min(ECO_MOMENTUM_CAPS.cap, (state.ecoMomentum && state.ecoMomentum.cap) || 0);
        const mult = evoEffect('cap_all') * bioCapMult * genusCapMult * structCapAll * ecoCapMult;

        return {
          rna:     Math.round(base.rna * mult),
          dna:     Math.round(base.dna * mult),
          protein: Math.round(base.protein * mult),
          atp:     Math.round(base.atp * mult),
          biomass: Math.round(base.biomass * mult)
        };
      }

      function getRates() {
        const gMult = getGlobalMultiplier();
        const season = SEASONS[state.seasonIdx] || SEASONS[0];
        const repBoost = 1 + (state.geneAlloc.replication || 0) * 0.08;
        const synBoost = 1 + (state.geneAlloc.synthesis || 0) * 0.09;
        const nrgBoost = 1 + (state.geneAlloc.bioenergy || 0) * 0.10;
        const rapidMult = pEvoRapidMult();

        // 进化节点效果（EVO_NODES.effects）× 当前危机减产（CRISES.penaltyRates）
        const evo = (k) => evoEffect('rate_' + k) * getCrisisPenalty(k);
        const ecoRes = (k) => {
          const mom = 1 + Math.min(ECO_MOMENTUM_CAPS[k] || 0.14, (state.ecoMomentum && state.ecoMomentum[k]) || 0);
          const buf = (state.ecoBuff && state.ecoBuff.remainingSec > 0 && state.ecoBuff.resId === k) ? state.ecoBuff.mult : 1;
          return mom * buf;
        };

        // 物种所属类群的进化期加成（GENERA[].era0Fx；物种定下来之前没有）
        const rnaGenus = genusFx('rate_rna');
        const dnaGenus = genusFx('rate_dna');
        const proGenus = genusFx('rate_protein');
        const atpGenus = genusFx('rate_atp');
        const bioGenus = genusFx('rate_biomass');

        const base = { rna: 0, dna: 0, protein: 0, atp: 0, biomass: 0 };
        for (const d of STRUCTURES) {
          const cnt = state.structures[d.id] || 0;
          if (!cnt || !d.rates) continue;
          for (const [k, v] of Object.entries(d.rates)) {
            const mult = (d.id === 'organelle' && k === 'rna') ? rapidMult : 1;
            base[k] += cnt * v * mult;
          }
        }
        if ((state.structures.colony || 0) > 0) base.biomass += state.structures.colony * 0.70;

        return {
          rna:     base.rna * repBoost * season.rnaMult * evo('rna') * rnaGenus * ecoRes('rna') * gMult,
          dna:     base.dna * repBoost * evo('dna') * dnaGenus * ecoRes('dna') * gMult,
          protein: base.protein * synBoost * season.atpMult * evo('protein') * proGenus * ecoRes('protein') * gMult,
          atp:     base.atp * nrgBoost * season.atpMult * evo('atp') * atpGenus * ecoRes('atp') * gMult,
          biomass: base.biomass * synBoost * evo('biomass') * bioGenus * ecoRes('biomass') * gMult
        };
      }

      function getEffectiveScale(def) {
        let delta = (def.scale - 1) * evoEffect('scale') * genusFx('scale') + pCreepDelta();
        delta = Math.max(0.08, delta);
        return Number((1 + delta).toFixed(3));
      }

      function getNodeCost(n) {
        const raw = (n && n.cost) || {};
        const m = pEvoCostMult();
        if (m === 1) return raw;
        const out = {};
        for (const [k, v] of Object.entries(raw)) {
          out[k] = Math.max(1, Math.round(v * m));
        }
        return out;
      }

      function getCrisisCost(c) {
        const raw = (c && c.resolveCost) || {};
        const m = pEvoCostMult();
        if (m === 1) return raw;
        const out = {};
        for (const [k, v] of Object.entries(raw)) {
          out[k] = Math.max(1, Math.round(v * m));
        }
        return out;
      }

      function getStructureSingleCost(def, offset = 0) {
        const owned = (state.structures[def.id] || 0) + offset;
        const factor = Math.pow(getEffectiveScale(def), owned) * pEvoCostMult();
        const c = {};
        for (const [k, base] of Object.entries(def.baseCost)) {
          c[k] = Math.max(1, Math.ceil(base * factor));
        }
        return c;
      }

      function getBulkInfo(def) {
        const mult = getEffectiveMult();
        const limit = mult === 'max' ? 100 : mult;
        const total = {};
        for (const k of Object.keys(def.baseCost)) total[k] = 0;
        let count = 0;

        for (let i = 0; i < limit; i++) {
          const step = getStructureSingleCost(def, i);
          let ok = true;
          for (const [k, v] of Object.entries(step)) {
            if ((state.resources[k] || 0) < total[k] + v) { ok = false; break; }
          }
          if (!ok) break;
          for (const [k, v] of Object.entries(step)) total[k] += v;
          count++;
        }

        if (count === 0) {
          const targetN = mult === 'max' ? 1 : mult;
          const preview = {};
          for (const k of Object.keys(def.baseCost)) preview[k] = 0;
          for (let i = 0; i < targetN; i++) {
            const step = getStructureSingleCost(def, i);
            for (const [k, v] of Object.entries(step)) preview[k] += v;
          }
          return { count: targetN, affordable: false, cost: preview };
        }
        return { count, affordable: true, cost: total };
      }

      function getCostProgressPct(costObj) {
        const entries = Object.entries(costObj);
        if (!entries.length) return 100;
        let sum = 0;
        for (const [k, req] of entries) {
          const cur = state.resources[k] || 0;
          sum += Math.min(1, cur / Math.max(1, req));
        }
        return (sum / entries.length) * 100;
      }

      function isCapBlocked(costObj) {
        const caps = getCaps();
        for (const [k, req] of Object.entries(costObj)) {
          if (req > (caps[k] || 0)) return k;
        }
        return null;
      }

      function estimateWaitSeconds(costObj) {
        if (isCapBlocked(costObj)) return Infinity;
        const rates = getRates();
        let maxSec = 0;
        for (const [k, req] of Object.entries(costObj)) {
          const lack = req - (state.resources[k] || 0);
          if (lack <= 0) continue;
          const r = rates[k] || 0;
          if (r <= 0) return null;
          maxSec = Math.max(maxSec, lack / r);
        }
        return maxSec;
      }

      function canAfford(costObj) {
        for (const [k, req] of Object.entries(costObj)) {
          if ((state.resources[k] || 0) < req) return false;
        }
        return true;
      }

      function payCost(costObj) {
        for (const [k, req] of Object.entries(costObj)) {
          state.resources[k] = Math.max(0, (state.resources[k] || 0) - req);
        }
      }

      function addResource(resId, amt) {
        if (!state.unlockedRes[resId]) return 0;
        const caps = getCaps();
        const prev = state.resources[resId] || 0;
        const next = Math.min(caps[resId], prev + amt);
        state.resources[resId] = next;
        return next - prev;
      }

      // 史前时间：≥1 亿年写「x.x亿年前」，更近的写「xxxx万年前」
      function formatAgeMa(ma, spaced = false) {
        const sp = spaced ? ' ' : '';
        const v = Math.max(0, Number(ma) || 0);
        if (v >= 100) return `${(v / 100).toFixed(1)}${sp}亿年前`;
        return `${Math.max(1, Math.round(v * 100))}${sp}万年前`;
      }

      function addLog(text, type = 'info') {
        state.logs.unshift({
          time: formatAgeMa(state.ageMa),
          type,
          text
        });
        if (state.logs.length > 80) state.logs.pop();
        renderLogs();
      }

      /* =====================================================================
       * EVOLUTION HELPERS · 进化树查询（所有「现在是什么形态 / 能不能选」都走这里）
       * ===================================================================== */
      function getEvoNode(id) {
        return EVO_BY_ID[id] || null;
      }

      function isNodeTaken(id, s = state) {
        return !!(s.techs && s.techs[id]);
      }

      // 某个分岔组里已经选了哪个选项（没选 = null）
      function getGroupChoice(groupId, s = state) {
        for (const n of EVO_NODES) {
          if (n.group === groupId && s.techs[n.id]) return n.id;
        }
        return null;
      }

      // 走了哪个界：null | 'animal' | 'plant' | 'fungi'
      function getKingdom(s = state) {
        for (const n of EVO_NODES) {
          if (n.setsKingdom && s.techs[n.id]) return n.setsKingdom;
        }
        return null;
      }

      function evoFlagIn(s, flag) {
        return EVO_NODES.some(n => s.techs[n.id] && n.flags && n.flags.includes(flag));
      }

      function hasEvoFlag(flag) {
        return evoFlagIn(state, flag);
      }

      const KINGDOM_NAMES = { animal: '动物', plant: '植物', fungi: '真菌' };

      // 当前是否有挡住继续进化的危机（gate: true）
      function isCrisisBlockingEvo(s = state) {
        if (!s || !s.activeCrisis) return null;
        const c = getCrisisDef(s.activeCrisis, s);
        return (c && c.gate) ? c : null;
      }

      // 被锁死（递归检查前置）：同组已选了别的选项 / 属于别的界 / 前置节点已被锁死
      function isNodeLocked(n, s = state, visited = null) {
        if (typeof n === 'string') n = EVO_BY_ID[n];
        if (!n || (s.techs && s.techs[n.id])) return false;
        if (n.group) {
          const c = getGroupChoice(n.group, s);
          if (c && c !== n.id) return true;
        }
        if (n.kingdom) {
          const k = getKingdom(s);
          if (k && k !== n.kingdom) return true;
        }
        const seen = visited || new Set();
        if (seen.has(n.id)) return false;
        seen.add(n.id);
        for (const pid of (n.prereqs || [])) {
          if (isNodeLocked(pid, s, seen)) return true;
        }
        if (n.prereqAny && n.prereqAny.length && n.prereqAny.every(pid => isNodeLocked(pid, s, seen))) {
          return true;
        }
        return false;
      }

      // 说明某个节点是被哪个分岔选择锁死的（未锁死返回 ''）
      function getNodeLockReason(n, s = state, visited = null) {
        if (typeof n === 'string') n = EVO_BY_ID[n];
        if (!n || (s.techs && s.techs[n.id])) return '';
        if (n.group) {
          const c = getGroupChoice(n.group, s);
          if (c && c !== n.id) {
            const cNode = EVO_BY_ID[c];
            const g = EVO_GROUPS[n.group];
            return `已在「${g ? g.title : n.group}」选择了「${cNode ? cNode.name : c}」，「${n.name}」路线已封闭。`;
          }
        }
        if (n.kingdom) {
          const k = getKingdom(s);
          if (k && k !== n.kingdom) {
            const kChoice = getGroupChoice('kingdom', s);
            const kNode = kChoice && EVO_BY_ID[kChoice];
            return `已在生命大分岔选择了「${kNode ? kNode.name : (KINGDOM_NAMES[k] || k)}」，${KINGDOM_NAMES[n.kingdom] || n.kingdom}路线已封闭。`;
          }
        }
        const seen = visited || new Set();
        if (seen.has(n.id)) return '';
        seen.add(n.id);
        for (const pid of (n.prereqs || [])) {
          const r = getNodeLockReason(pid, s, seen);
          if (r) return r;
        }
        if (n.prereqAny && n.prereqAny.length && n.prereqAny.every(pid => isNodeLocked(pid, s, seen))) {
          return getNodeLockReason(n.prereqAny[0], s, seen) || '前置路线均已封闭。';
        }
        return '';
      }

      // 现在就能选：没走过、没锁死、没被大灭绝危机挡住、前置都满足
      function isNodeAvailable(n, s = state, ignoreCrisisGate = false) {
        if (typeof n === 'string') n = EVO_BY_ID[n];
        if (!n || (s.techs && s.techs[n.id]) || isNodeLocked(n, s)) return false;
        if (!ignoreCrisisGate && isCrisisBlockingEvo(s)) return false;
        if (n.kingdom && getKingdom(s) !== n.kingdom) return false;
        if (!(n.prereqs || []).every(p => !!(s.techs && s.techs[p]))) return false;
        if (n.prereqAny && n.prereqAny.length && !n.prereqAny.some(p => !!(s.techs && s.techs[p]))) return false;
        return true;
      }

      function isTechAvailable(t) {
        return isNodeAvailable(t);
      }

      // 算出到达某个节点所需的全部前置链（拓扑顺序，含自己）
      const PATH_TO_NODE_CACHE = {};
      function getPathToNode(nodeId) {
        if (PATH_TO_NODE_CACHE[nodeId]) return PATH_TO_NODE_CACHE[nodeId];
        const out = [];
        const seen = new Set();
        const walk = (id) => {
          if (seen.has(id)) return;
          const n = EVO_BY_ID[id];
          if (!n) return;
          seen.add(id);
          for (const p of (n.prereqs || [])) walk(p);
          out.push(id);
        };
        walk(nodeId);
        PATH_TO_NODE_CACHE[nodeId] = out;
        return out;
      }

      // 查询某物种在当前路线下的状态：'determined' | 'reachable' | 'locked'
      function getSpeciesRouteStatus(speciesId, s = state) {
        const leaf = LEAF_BY_SPECIES[speciesId];
        if (!leaf) return { status: 'locked', leaf: null, reason: '未在进化树中登记', stepsLeft: 99, remainingForks: [] };
        if (s.techs && s.techs[leaf.id]) {
          return { status: 'determined', leaf, reason: '', stepsLeft: 0, remainingForks: [] };
        }
        if (isNodeLocked(leaf, s)) {
          return { status: 'locked', leaf, reason: getNodeLockReason(leaf, s), stepsLeft: 99, remainingForks: [] };
        }
        const chain = getPathToNode(leaf.id);
        const remaining = chain.filter(id => !(s.techs && s.techs[id]));
        const remainingForks = remaining.map(id => EVO_BY_ID[id]).filter(n => n && n.kind === 'fork');
        return { status: 'reachable', leaf, reason: '', stepsLeft: remaining.length, remainingForks };
      }

      function getReachableSpecies(s = state) {
        return SPECIES_CATALOG.filter(sp => getSpeciesRouteStatus(sp.id, s).status !== 'locked');
      }

      // 走过的节点（按走的先后）
      function getEvoPath(s = state) {
        const seen = {};
        const out = [];
        for (const id of (s.evoPath || [])) {
          if (s.techs[id] && EVO_BY_ID[id] && !seen[id]) { seen[id] = true; out.push(id); }
        }
        // 防御：techs 里有但路径里没有的，按表顺序补在后面
        for (const n of EVO_NODES) {
          if (s.techs[n.id] && !seen[n.id]) { seen[n.id] = true; out.push(n.id); }
        }
        return out;
      }

      // 已选的分岔（印记 / 界）：[{ group, node }]
      function getImprints(s = state) {
        return Object.keys(EVO_GROUPS)
          .map(g => ({ group: EVO_GROUPS[g], node: EVO_BY_ID[getGroupChoice(g, s)] || null }))
          .filter(x => x.node);
      }

      // 效果合并（按 state.techs 缓存，techs 变化时自动重算）
      const EFFECT_DEFAULTS = { click_rna_base: 1 };
      let evoFxCache = null, evoFxTechs = null, evoFxCount = -1;
      function computeEvoEffects(s) {
        const fx = {};
        for (const [k, rule] of Object.entries(EFFECT_RULES)) {
          fx[k] = rule === 'mul' ? 1 : (rule === 'flag' ? false : (EFFECT_DEFAULTS[k] || 0));
        }
        for (const n of EVO_NODES) {
          if (!s.techs[n.id] || !n.effects) continue;
          for (const [k, v] of Object.entries(n.effects)) {
            const rule = EFFECT_RULES[k] || 'mul';
            if (rule === 'mul') fx[k] = (fx[k] == null ? 1 : fx[k]) * v;
            else if (rule === 'add') fx[k] = (fx[k] || 0) + v;
            else if (rule === 'max') fx[k] = Math.max(fx[k] || 0, v);
            else if (rule === 'flag') fx[k] = fx[k] || !!v;
          }
        }
        return fx;
      }
      function evoEffect(key) {
        const n = Object.keys(state.techs).length;
        if (!evoFxCache || evoFxTechs !== state.techs || evoFxCount !== n) {
          evoFxCache = computeEvoEffects(state);
          evoFxTechs = state.techs;
          evoFxCount = n;
        }
        const v = evoFxCache[key];
        if (v == null) return EFFECT_RULES[key] === 'flag' ? false : (EFFECT_RULES[key] === 'mul' || !EFFECT_RULES[key] ? 1 : (EFFECT_DEFAULTS[key] || 0));
        return v;
      }

      // 当前危机对某种资源产出的减产倍率（使用按路线 variant 后的危机定义；有免疫效果的不减产）
      function getCrisisPenalty(resId) {
        const c = state.activeCrisis && getCrisisDef(state.activeCrisis);
        if (!c || !c.penaltyRates || c.penaltyRates[resId] == null) return 1;
        if (c.immuneEffect && evoEffect(c.immuneEffect)) return 1;
        return c.penaltyRates[resId];
      }

      // 还没走任何带 stage 的节点时的默认形态
      const STAGE_DEFAULTS = {
        rna:       { formLabel: '裸露 RNA 团', stageLabel: 'RNA 世界', cellTitle: '原始汤（还没有细胞膜）', heroForm: 'rna' },
        protocell: { formLabel: '原初脂质泡', stageLabel: '原初细胞', cellTitle: '原始脂质泡', heroForm: 'cell' }
      };

      function getShownSpeciesId() {
        if (previewSpecies3D) {
          return state.inspectedSpeciesId || getLeafSpeciesId() || (getReachableSpecies()[0] && getReachableSpecies()[0].id) || 'homo_sapiens';
        }
        return (state.speciesFinalized && state.speciesFinalized.speciesId) || getLeafSpeciesId() || null;
      }

      /* 当前进化形态的唯一来源：主角画法、场景、标签、细胞内部视图都从这里取。
       * 返回 { stage, rank, node, kingdom, heroForm, heroFallback, habitat, sessile, heroDesc,
       *        label, cellTitle, stageLabel, scene, hasMembrane, isProk, isEuk, isMulti, isVert,
       *        showSpecies, speciesId, leafSpeciesId, finale }
       * 外部一律调用 getEvoStage()（带缓存）。 */
      function computeEvoStage() {
        const techs = state.techs;
        let node = null, rank = -1;
        let sceneNode = null;
        let badgeNode = null;
        let finale = false;
        for (const n of EVO_NODES) {
          if (!techs[n.id]) continue;
          if (n.finale) finale = true;
          if (n.stage) {
            const r = STAGE_RANK[n.stage] != null ? STAGE_RANK[n.stage] : 0;
            if (r > rank || (r === rank && (n.tier || 0) >= (node.tier || 0))) { node = n; rank = r; }
          }
          if (n.scene && (!sceneNode || (n.tier || 0) >= (sceneNode.tier || 0))) sceneNode = n;
          if (n.stageLabel && (!badgeNode || (n.tier || 0) >= (badgeNode.tier || 0))) badgeNode = n;
        }
        let stage, base;
        if (node) { stage = node.stage; base = node; }
        else if ((state.structures.membrane || 0) > 0) { stage = 'protocell'; rank = 1; base = STAGE_DEFAULTS.protocell; }
        else { stage = 'rna'; rank = 0; base = STAGE_DEFAULTS.rna; }

        let label = base.formLabel || STAGE_DEFAULTS.rna.formLabel;
        for (const id of getEvoPath()) {
          const n = EVO_BY_ID[id];
          if (n.labelMods && n.labelMods[stage]) label = n.labelMods[stage];
        }
        const kingdom = getKingdom();
        const leafSpeciesId = getLeafSpeciesId();
        const speciesId = getShownSpeciesId();
        const showSpecies = !!(previewSpecies3D || state.speciesFinalized || leafSpeciesId);
        let cellTitle = base.cellTitle || '细胞';
        const sp = speciesId ? getSpeciesDef(speciesId) : null;
        const cellKindLabel = kingdom === 'plant' ? '植物细胞' : (kingdom === 'fungi' ? '真菌细胞' : '动物细胞');
        if (showSpecies && sp) {
          const g = getGenusDef(sp.genusId) || NO_GENUS;
          label = `${sp.name} (${g.shortName})`;
          cellTitle = `${sp.name}的单个${cellKindLabel}`;
        } else if (rank >= 4) {
          cellTitle = `${label}的单个${cellKindLabel}`;
        }
        return {
          stage, rank: showSpecies ? STAGE_RANK.species : rank, node, kingdom,
          heroForm: base.heroForm || (rank >= 1 ? 'cell' : 'rna'),
          heroFallback: base.heroFallback || null,
          habitat: base.habitat || 'water',
          sessile: !!base.sessile || !!(sp && sp.sessile),
          heroDesc: base.heroDesc || null,
          label, cellTitle,
          stageLabel: badgeNode ? badgeNode.stageLabel : (techs.lipid_vesicle ? '原初细胞' : 'RNA 世界'),
          scene: sceneNode ? sceneNode.scene : DEFAULT_SCENE,
          hasMembrane: rank >= 1,
          isProk: rank >= 2,
          // 细胞核是视觉提示：先造出细胞核时细胞看起来也会变大、出现核
          isEuk: rank >= 3 || (state.structures.nucleus || 0) > 0,
          isMulti: rank >= 4,
          isVert: rank >= 5 && kingdom === 'animal',
          showSpecies, speciesId, leafSpeciesId, finale
        };
      }

      // 每帧会被调用很多次（主角、场景、点击判定…），按「影响形态的状态」做个小缓存
      let evoStageCache = null, evoStageTechs = null, evoStageKey = '';
      function getEvoStage() {
        const s = state;
        const key = [
          Object.keys(s.techs).length, (s.evoPath || []).length,
          (s.structures.membrane || 0) > 0 ? 1 : 0, (s.structures.nucleus || 0) > 0 ? 1 : 0,
          previewSpecies3D ? 1 : 0, s.inspectedSpeciesId || '',
          s.speciesFinalized ? s.speciesFinalized.speciesId : ''
        ].join('|');
        if (!evoStageCache || evoStageTechs !== s.techs || evoStageKey !== key) {
          evoStageCache = computeEvoStage();
          evoStageTechs = s.techs;
          evoStageKey = key;
        }
        return evoStageCache;
      }

      /* ---------------- 场景地图：选哪张图 + 用哪套布局 ---------------- */
      const MAP_LAYOUTS = window.STARFIRE_MAP_LAYOUTS || (window.STARFIRE_MAP_LAYOUTS = {});
      const FALLBACK_LAYOUT = { view: 'underwater', hero: [195, 131], heroSpots: {}, landmarks: [], decor: {}, fauna: {} };
      const layoutSidecarTried = {};

      function imgReady(key) {
        const im = IMG_POOL[key];
        return !!(im && im.complete && im.naturalWidth);
      }

      // 沿着 SCENE_MAPS.fallback 链找到一张已经加载好的图（新图还没画好时用旧图顶上）
      function resolveMapImageKey(key) {
        let k = key;
        const guard = {};
        while (k && !guard[k]) {
          guard[k] = true;
          if (imgReady(k)) return k;
          k = SCENE_MAPS[k] ? SCENE_MAPS[k].fallback : null;
        }
        return imgReady(DEFAULT_SCENE) ? DEFAULT_SCENE : key;
      }

      // 旁车 json 里地标可以只写 kind（美术用语），这里换成引擎用的 role（点了产什么）
      const LANDMARK_KIND_TO_ROLE = { energy: 'rna', mineral: 'protein', gene: 'dna', food: 'biomass' };
      const LANDMARK_ROLES = { rna: 1, protein: 1, dna: 1, biomass: 1 };

      /* 布局缺字段时补齐（旁车 json 可能只写了一部分）。
       * 注意：只补「必需」的 hero / view；decor、fauna、lights 绝不从默认海底布局继承，
       * 否则瀑布、热泉、鱼群会漏到陆地图上。没写 = 这张图没有。 */
      function normalizeLayout(raw) {
        const base = MAP_LAYOUTS._default || FALLBACK_LAYOUT;
        const L = Object.assign({}, raw);
        if (!Array.isArray(L.hero)) L.hero = base.hero || FALLBACK_LAYOUT.hero;
        if (!L.view) L.view = 'underwater';
        if (!L.heroSpots || typeof L.heroSpots !== 'object') L.heroSpots = {};
        L.landmarks = (Array.isArray(L.landmarks) ? L.landmarks : []).map((lm) => {
          const m = Object.assign({}, lm);
          if (!LANDMARK_ROLES[m.role]) m.role = LANDMARK_KIND_TO_ROLE[m.role] || LANDMARK_KIND_TO_ROLE[m.kind] || m.role;
          return m;
        }).filter(m => LANDMARK_ROLES[m.role]);
        if (!Array.isArray(L.lights)) L.lights = [];
        if (!L.decor || typeof L.decor !== 'object') L.decor = {};
        if (!L.fauna || typeof L.fauna !== 'object') L.fauna = {};
        return L;
      }

      // 没有内嵌布局的地图：图片加载成功后去取 assets/maps/<key>.layout.json（取不到就继续用默认布局）
      function fetchLayoutSidecar(key) {
        if (typeof fetch !== 'function' || location.protocol === 'file:') return;
        fetch(`./assets/maps/${key}.layout.json`, { cache: 'no-cache' })
          .then(r => (r.ok ? r.json() : null))
          .then(j => {
            if (j && typeof j === 'object' && !Array.isArray(j)) {
              MAP_LAYOUTS[key] = j;
              particlesLayout = null; // 让气泡、三叶虫按新布局重撒
            }
          })
          .catch(() => {});
      }

      const normalizedLayouts = new Map();
      function getMapLayout(key) {
        let L = MAP_LAYOUTS[key];
        if (!L) {
          if (key && !layoutSidecarTried[key] && imgReady(key)) {
            layoutSidecarTried[key] = true;
            fetchLayoutSidecar(key);
          }
          L = MAP_LAYOUTS._default || FALLBACK_LAYOUT;
        }
        let N = normalizedLayouts.get(L);
        if (!N) { N = normalizeLayout(L); normalizedLayouts.set(L, N); }
        return N;
      }

      function sceneEpochOf(key) {
        return (SCENE_MAPS[key] && SCENE_MAPS[key].epoch) || 1;
      }

      // 沿着前置链找到某个物种叶子对应的默认场景图
      function getSpeciesDefaultScene(speciesId) {
        const leaf = LEAF_BY_SPECIES[speciesId];
        if (!leaf) return 'map_ep5_devonian';
        const chain = getPathToNode(leaf.id);
        let scene = 'map_ep5_devonian';
        for (const id of chain) {
          const n = EVO_BY_ID[id];
          if (n && n.scene) scene = n.scene;
        }
        return scene;
      }

      // 真实进度对应的场景 key（不含预览；includeCrisis = 危机时换成危机图）
      function getLiveSceneKey(includeCrisis = true, withSpeciesPreview = false) {
        const evo = getEvoStage();
        let key = evo.scene;
        if (withSpeciesPreview && previewSpecies3D && evo.speciesId) {
          key = getSpeciesDefaultScene(evo.speciesId);
        } else if (state.speciesFinalized && sceneEpochOf(key) < 5) {
          key = getSpeciesDefaultScene(state.speciesFinalized.speciesId);
        }
        if (includeCrisis && state.activeCrisis) {
          const cd = getCrisisDef(state.activeCrisis);
          if (cd && cd.scene) key = cd.scene;
        }
        return key;
      }

      // 调试：强制显示某张场景图（window.__forceScene('map_carb_swamp')；传 null 取消）
      let debugSceneKey = null;
      const ASSET_VER = '52';
      function withAssetVer(url) {
        if (!url || typeof url !== 'string') return url;
        if (url.startsWith('data:') || url.includes('?')) return url;
        return `${url}?v=${ASSET_VER}`;
      }
      // 地图图片按需加载：assets_manifest 里还没登记的新地图（美术刚交付）也能显示；
      // 图片不存在就安静失败，继续沿 fallback 链用旧图
      function ensureMapImage(key) {
        if (!key || IMG_POOL[key] || !SCENE_MAPS[key] && !SPRITE_URIS[key] && !/^map_/.test(key)) return;
        const im = new Image();
        im.onload = () => { if (ctx2d && pxCanvas) renderPixelScene(performance.now(), 0); };
        im.onerror = () => { im.__failed = true; };
        im.src = withAssetVer(SPRITE_URIS[key] || `./assets/maps/${key}.webp`);
        IMG_POOL[key] = im;
      }
      window.__forceScene = (key) => {
        debugSceneKey = key || null;
        if (key) ensureMapImage(key);
        if (ctx2d && pxCanvas) renderPixelScene(performance.now(), 0.016);
        return debugSceneKey;
      };

      // 当前画面：{ key 逻辑场景, drawKey 实际画的图, label, crisis, num 纪元号, layout, preview }
      function getSceneInfo() {
        let key = getLiveSceneKey(false, true);
        let crisis = null;
        const preview = debugSceneKey || (sceneEpochOverride > 0 ? PREVIEW_SCENES[sceneEpochOverride - 1] : null);
        if (preview) {
          key = preview;
          for (const c of Object.values(CRISES)) if (c.scene === key) crisis = c.id;
        } else if (state.activeCrisis && CRISES[state.activeCrisis]) {
          crisis = state.activeCrisis;
          const cd = getCrisisDef(crisis);
          key = (cd && cd.scene) || key;
        }
        if (!IMG_POOL[key]) ensureMapImage(key);
        const drawKey = resolveMapImageKey(key);
        const def = SCENE_MAPS[key] || {};
        const drawDef = SCENE_MAPS[drawKey] || def;
        return {
          key, drawKey, crisis,
          mapKey: drawKey,
          label: def.label || key,
          num: drawDef.epoch || def.epoch || 1,
          // 布局跟着「实际画出来的那张图」走：新图没画好时用旧图 + 旧图的布局，地标不会错位
          layout: getMapLayout(drawKey),
          preview: !!preview
        };
      }

      // 兼容旧调用：当前场景的纪元号（1–5）
      function getLiveEpochNumber() {
        return sceneEpochOf(getLiveSceneKey(false));
      }

      // 把当前场景记为「已经看过」（读档 / 调试预设后调用，避免刷新时重复播报和闪屏）
      function markSceneSeen() {
        const key = getLiveSceneKey(false);
        if (!state.seenScenes || typeof state.seenScenes !== 'object') state.seenScenes = {};
        state.seenScenes[key] = true;
        state.lastSceneKey = key;
      }
      // 场景切换记忆：第一次进入新场景才播报 + 闪一下（刷新页面不会重复）
      function refreshSceneMemory() {
        const key = getLiveSceneKey(false);
        if (key === state.lastSceneKey) return;
        if (!state.seenScenes) state.seenScenes = {};
        if (!state.seenScenes[key]) {
          state.seenScenes[key] = true;
          const def = SCENE_MAPS[key];
          if (def && def.enterLog) addLog(def.enterLog, 'milestone');
          sceneEpochOverride = 0;
          epochTransitionFlash = 1.0;
          const btn = document.getElementById('btnCycleSceneEpoch');
          if (btn) btn.textContent = '环境: 实时';
        }
        state.lastSceneKey = key;
      }

      function getOrganismStageLabel() {
        return getEvoStage().label;
      }

      function getActiveLayout() {
        return getSceneInfo().layout;
      }

      function getHeroWorldPos() {
        const evo = getEvoStage();
        const L = getActiveLayout();
        const spots = L.heroSpots || {};
        let p;
        if (evo.showSpecies && evo.speciesId) {
          const sp = getSpeciesDef(evo.speciesId);
          const mv = (sp && sp.move) || 'land';
          if (mv === 'sessile_water') p = spots.water || spots.swim;
          else if (mv === 'sessile') p = spots.land;
          else if (mv === 'swim') p = spots.swim || spots.water;
          else if (mv === 'fly') p = spots.fly;
          else p = spots.land;
        } else if (evo.habitat === 'land') {
          p = spots.land;
        } else {
          p = spots.water;
        }
        p = p || L.hero || FALLBACK_LAYOUT.hero;
        return { x: p[0], y: p[1] };
      }

      // 地标查询：按 role 找（rna / protein / dna / biomass）
      function getLandmark(role, L = getActiveLayout()) {
        return (L.landmarks || []).find(m => m.role === role) || null;
      }

      /* =====================================================================
       * 4. 416×234 SEA-OF-STARS / EASTWARD PIXEL-ART ENGINE
       *    (PixelOE Contrast-Expanded Cel Clusters + 4×4 Bayer Dithering + Evolving Cell & World)
       * ===================================================================== */
      const SPRITE_URIS = window.STARFIRE_ASSET_PATHS || {};
      const IMG_POOL = {};
      let assetsReadyCount = 0;

      const pxCanvas = document.getElementById('pixelStageCanvas');
      const ctx2d = pxCanvas.getContext('2d', { alpha: false });

      // 416 x 234 Logical Pixel Space (layouts, hitboxes, camera, procedural FX)
      // + 640 x 360 Native Option-A Display Composite Framebuffer (full-res maps & sprites!)
      const WORLD_W = 416;
      const WORLD_H = 234;
      const HI_W = 640;
      const HI_H = 360;
      const RSX = HI_W / WORLD_W;
      const RSY = HI_H / WORLD_H;

      const worldCanvas = document.createElement('canvas');
      worldCanvas.width = WORLD_W;
      worldCanvas.height = WORLD_H;
      const wCtx = worldCanvas.getContext('2d');
      wCtx.imageSmoothingEnabled = false;

      const hiCanvas = document.createElement('canvas');
      hiCanvas.width = HI_W;
      hiCanvas.height = HI_H;
      const hiCtx = hiCanvas.getContext('2d', { alpha: false });
      hiCtx.imageSmoothingEnabled = false;

      function flushWorldToHi() {
        hiCtx.imageSmoothingEnabled = false;
        hiCtx.drawImage(worldCanvas, 0, 0, WORLD_W, WORLD_H, 0, 0, HI_W, HI_H);
        wCtx.clearRect(0, 0, WORLD_W, WORLD_H);
      }

      // 4x4 Ordered Bayer Threshold Matrix (0..1) for Authentic Retro Pixel Dithering & Point Lights!
      const BAYER4 = [
        [0/16,  8/16,  2/16, 10/16],
        [12/16, 4/16, 14/16,  6/16],
        [3/16, 11/16,  1/16,  9/16],
        [15/16, 7/16, 13/16,  5/16]
      ];

      function preloadPixelAssets() {
        Object.entries(SPRITE_URIS).forEach(([key, uri]) => {
          const im = new Image();
          im.onload = () => {
            assetsReadyCount++;
            if (ctx2d && pxCanvas) renderPixelScene(performance.now(), 0);
          };
          im.src = withAssetVer(uri);
          IMG_POOL[key] = im;
        });
      }

      // 2.5D Pan & Zoom Camera in 416x234 Pixel Space
      let panU = 208;
      let panV = 117;
      let camZoom = 1.0;
      let camGlideTarget = null;
      let isDraggingCam = false;
      let dragStartX = 0, dragStartY = 0, dragMoved = false;
      let hoveredLandmarkAction = null;
      let badgesVisible = true;
      let stageExpanded = false;
      let sceneEpochOverride = 0;
      let epochTransitionFlash = 0;

      const ventBubbles = [];
      const reefBubbles = [];
      const waterfallDrops = [];
      const envMotes = [];
      const bgFishSchool = [];
      const trilobiteWalkers = [];
      const burstParticles = [];

      // 跟地图布局绑定的粒子（热泉 / 礁石气泡、三叶虫）：换了布局就重新撒
      let particlesLayout = null;
      function initLayoutParticles(L) {
        particlesLayout = L;
        const decor = (L && L.decor) || {};
        const fauna = (L && L.fauna) || {};
        ventBubbles.length = 0;
        const ventOrigins = decor.ventBubbles || [];
        for (let i = 0; i < 28 && ventOrigins.length; i++) {
          const o = ventOrigins[i % ventOrigins.length];
          ventBubbles.push({
            ox: o[0], oy: o[1],
            x: o[0] + (Math.random() - 0.5) * 9,
            y: o[1] - Math.random() * 40,
            vy: 9 + Math.random() * 10,
            sz: i % 4 === 0 ? 2 : 1,
            phase: Math.random() * 6.28,
            warm: i % 3 === 0
          });
        }
        reefBubbles.length = 0;
        const reefOrigins = decor.reefBubbles || [];
        for (let i = 0; i < 18 && reefOrigins.length; i++) {
          const rx = reefOrigins[i % reefOrigins.length][0];
          const ry = reefOrigins[i % reefOrigins.length][1];
          reefBubbles.push({
            ox: rx, oy: ry,
            x: rx + (Math.random() - 0.5) * 22,
            y: ry - Math.random() * 28,
            vy: 6.5 + Math.random() * 7,
            phase: Math.random() * 6.28
          });
        }
        trilobiteWalkers.length = 0;
        const trSpots = (fauna.trilobites && fauna.trilobites.spots) || [];
        trSpots.forEach((p, idx) => {
          trilobiteWalkers.push({ cx: p[0], cy: p[1], rx: p[2], ry: p[3], spd: p[4], phase: idx * 2.1 });
        });
      }

      function initVoxelScene3D() {
        preloadPixelAssets();
        initLayoutParticles(getMapLayout(DEFAULT_SCENE));
        waterfallDrops.length = 0;
        for (let i = 0; i < 22; i++) {
          waterfallDrops.push({
            prog: Math.random(),
            spd: 0.65 + Math.random() * 0.45,
            lane: (Math.random() - 0.5) * 7
          });
        }
        envMotes.length = 0;
        for (let i = 0; i < 48; i++) {
          if (i < 34) {
            envMotes.push({
              x: Math.random() * WORLD_W,
              y: Math.random() * WORLD_H,
              vx: 9 + Math.random() * 14,
              vy: 6 + Math.random() * 10,
              ph: Math.random() * 6.28
            });
          } else {
            const k = i - 33;
            envMotes.push({
              x: ((k * 0.6180339887) % 1) * WORLD_W,
              y: ((k * 0.3819660113 + 0.17) % 1) * WORLD_H,
              vx: 9 + ((k * 0.7548776662) % 1) * 14,
              vy: 6 + ((k * 0.569840291) % 1) * 10,
              ph: ((k * 0.4142135623) % 1) * 6.28
            });
          }
        }
        bgFishSchool.length = 0;
        const fishTypes = ['clownfish', 'tangfish', 'clownfish', 'tangfish', 'clownfish', 'tangfish'];
        for (let i = 0; i < 6; i++) {
          bgFishSchool.push({
            kind: fishTypes[i],
            prog: (i / 6 + Math.random() * 0.12) % 1,
            spd: 0.042 + (i % 3) * 0.012,
            laneY: (i - 2.5) * 13,
            dir: i % 2 === 0 ? 1 : -1
          });
        }
        resizeScene3D();
      }

      function getViewTransform() {
        const cw = pxCanvas.width || 800;
        const ch = pxCanvas.height || 450;
        // contain：缩放 1 时完整显示整张 416×234 场景（舞台本身已锁定同比例，几乎无黑边）
        const baseScale = Math.min(cw / WORLD_W, ch / WORLD_H);
        const scale = baseScale * camZoom;
        const halfW = (cw * 0.5) / scale;
        const halfH = (ch * 0.5) / scale;
        panU = halfW >= WORLD_W * 0.5 ? WORLD_W * 0.5 : Math.max(halfW, Math.min(WORLD_W - halfW, panU));
        panV = halfH >= WORLD_H * 0.5 ? WORLD_H * 0.5 : Math.max(halfH, Math.min(WORLD_H - halfH, panV));
        return {
          cw, ch, scale,
          ox: Math.round(cw * 0.5 - panU * scale),
          oy: Math.round(ch * 0.5 - panV * scale)
        };
      }

      function updateCamera3DTransform() {
        getViewTransform();
      }

      function resizeScene3D() {
        const stageEl = document.getElementById('bioStage');
        const frameEl = document.getElementById('stageFrame');
        if (!stageEl || !pxCanvas) return;
        const ratio = WORLD_W / WORLD_H;
        const availW = Math.max(280, (frameEl && frameEl.clientWidth) || stageEl.parentElement.clientWidth || 800);
        let maxH;
        if (stageExpanded && frameEl) {
          maxH = Math.max(200, frameEl.clientHeight || (window.innerHeight - 60));
        } else {
          // 标准视窗：高度不超过屏幕高度的 56%，上限 720px（与 civ.html 统一大视窗体验）
          maxH = Math.max(220, Math.min(window.innerHeight * 0.56, 720));
        }
        let w = availW;
        let h = w / ratio;
        if (h > maxH) { h = maxH; w = h * ratio; }
        w = Math.floor(w); h = Math.floor(h);
        stageEl.style.width = w + 'px';
        stageEl.style.height = h + 'px';
        stageEl.style.aspectRatio = '';
        if (frameEl && !stageExpanded) frameEl.style.height = h + 'px';
        else if (frameEl) frameEl.style.height = '';
        const dpr = Math.min(3, Math.max(1, window.devicePixelRatio || 1));
        pxCanvas.width = Math.round(w * dpr);
        pxCanvas.height = Math.round(h * dpr);
        ctx2d.imageSmoothingEnabled = false;
        getViewTransform();
      }

      // 顶栏「镜头」按钮：文字取当前地图地标小标签的第一个词，地图上没有 / 还没解锁就隐藏
      const CAM_FOCUS_ROLE = { vent: 'rna', mineral: 'protein', reef: 'dna', shore: 'biomass' };
      function syncCamFocusButtons() {
        const L = getActiveLayout();
        for (const key of Object.keys(CAM_FOCUS_ROLE)) {
          const btn = document.querySelector(`[data-camfocus="${key}"]`);
          if (!btn) continue;
          const lm = getLandmark(CAM_FOCUS_ROLE[key], L);
          const show = !!lm && isLandmarkActive(lm);
          if (btn.classList.contains('hidden') === show) btn.classList.toggle('hidden', !show);
          if (lm) {
            const txt = String(lm.label || lm.name || '').split(/\s+/)[0];
            if (txt && btn.textContent !== txt) btn.textContent = txt;
          }
        }
      }

      function syncOrganism3DVoxels() {
        const shownSpeciesId = getShownSpeciesId();

        const prevBanner = document.getElementById('speciesPreviewBanner');
        if (prevBanner) {
          prevBanner.classList.toggle('hidden', !previewSpecies3D);
          prevBanner.classList.toggle('flex', previewSpecies3D);
          if (previewSpecies3D) {
            const spDef = SPECIES_CATALOG.find(x => x.id === shownSpeciesId) || SPECIES_CATALOG[0];
            document.getElementById('speciesPreviewLabel').textContent = spDef.name;
          }
        }
        syncCamFocusButtons();

        refreshSceneMemory();
        const epInfo = getSceneInfo();
        const epBadge = document.getElementById('sceneEpochBadge');
        if (epBadge) {
          epBadge.textContent = (epInfo.preview ? '预览：' : '环境：') + epInfo.label;
          const crisisDef = epInfo.crisis ? getCrisisDef(epInfo.crisis) : null;
          epBadge.className = 'shrink-0 px-1.5 py-0.5 rounded text-xs font-semibold ' + (
            crisisDef && crisisDef.badgeCls ? crisisDef.badgeCls :
            epInfo.preview                  ? 'bg-amber-700 text-white' :
                                              'bg-teal-800 text-amber-50'
          );
        }
      }

      function worldToScreenPct(wx, wy, vt) {
        const sx = wx * vt.scale + vt.ox;
        const sy = wy * vt.scale + vt.oy;
        return {
          pctX: (sx / vt.cw) * 100,
          pctY: (sy / vt.ch) * 100
        };
      }

      function screenClientToWorld(clientX, clientY) {
        const rect = pxCanvas.getBoundingClientRect();
        const dprX = pxCanvas.width / Math.max(1, rect.width);
        const dprY = pxCanvas.height / Math.max(1, rect.height);
        const cx = (clientX - rect.left) * dprX;
        const cy = (clientY - rect.top) * dprY;
        const vt = getViewTransform();
        return {
          wx: (cx - vt.ox) / vt.scale,
          wy: (cy - vt.oy) / vt.scale
        };
      }

      function projectBadge(elId, wx, wy, visible, vt) {
        const el = document.getElementById(elId);
        if (!el) return;
        if (!visible || (!badgesVisible && elId !== 'badgePhage')) {
          el.classList.add('hidden');
          return;
        }
        const p = worldToScreenPct(wx, wy, vt);
        if (p.pctX < 4 || p.pctX > 96 || p.pctY < 5 || p.pctY > 95) {
          el.classList.add('hidden');
          return;
        }
        el.classList.remove('hidden');
        el.style.left = `${p.pctX.toFixed(1)}%`;
        el.style.top = `${p.pctY.toFixed(1)}%`;
      }

      /* --- Aseprite-Grade Cel-Shaded + 4x4 Bayer-Dithered Pixel Primitives --- */
      function pxDot(ctx, x, y, col, w = 1, h = 1) {
        ctx.fillStyle = col;
        ctx.fillRect(Math.round(x), Math.round(y), w, h);
      }

      // Volumetric 3-Tone Cel-Shaded + 4x4 Bayer-Dithered Pixel Sphere with 1px Sel-Out Border!
      function drawCelPixelSphere(ctx, cx, cy, r, colHi, colMid, colLo, colBorder, wobbleFn = null) {
        const ix = Math.round(cx), iy = Math.round(cy), ir = Math.max(2, Math.round(r));
        const maxR = ir + 4;
        const spans = [];
        for (let dy = -maxR; dy <= maxR; dy++) {
          let rowMin = 999, rowMax = -999;
          for (let dx = -maxR; dx <= maxR; dx++) {
            const ang = Math.atan2(dy, dx);
            const effR = wobbleFn ? wobbleFn(ang) : ir;
            if (dx * dx + dy * dy <= effR * effR) {
              if (dx < rowMin) rowMin = dx;
              if (dx > rowMax) rowMax = dx;
            }
          }
          spans.push([dy, rowMin, rowMax]);
        }

        const invR = 1.0 / Math.max(2, ir);
        for (let i = 0; i < spans.length; i++) {
          const [dy, x0, x1] = spans[i];
          if (x0 > x1) continue;
          const prev = i > 0 ? spans[i - 1] : [0, 999, -999];
          const next = i < spans.length - 1 ? spans[i + 1] : [0, 999, -999];
          const py = iy + dy;
          const bRow = BAYER4[py & 3];
          for (let dx = x0; dx <= x1; dx++) {
            const px = ix + dx;
            const isEdge = (dx === x0 || dx === x1 || dx < prev[1] || dx > prev[2] || dx < next[1] || dx > next[2]);
            if (isEdge && colBorder) {
              ctx.fillStyle = colBorder;
              ctx.fillRect(px, py, 1, 1);
              continue;
            }
            // Directional sunlit illumination from top-left (-0.62, -0.78) + 4x4 Bayer dithering!
            const nx = dx * invR, ny = dy * invR;
            const lit = (-0.62 * nx - 0.78 * ny) * 0.5 + 0.52 + (bRow[px & 3] - 0.5) * 0.24;
            ctx.fillStyle = lit > 0.68 ? colHi : (lit > 0.34 ? colMid : colLo);
            ctx.fillRect(px, py, 1, 1);
          }
        }
      }

      function drawPixelRing(ctx, cx, cy, r, colRing, wobbleFn = null) {
        const ix = Math.round(cx), iy = Math.round(cy), ir = Math.max(2, Math.round(r));
        const maxR = ir + 4;
        const spans = [];
        for (let dy = -maxR; dy <= maxR; dy++) {
          let rowMin = 999, rowMax = -999;
          for (let dx = -maxR; dx <= maxR; dx++) {
            const ang = Math.atan2(dy, dx);
            const effR = wobbleFn ? wobbleFn(ang) : ir;
            if (dx * dx + dy * dy <= effR * effR) {
              if (dx < rowMin) rowMin = dx;
              if (dx > rowMax) rowMax = dx;
            }
          }
          spans.push([dy, rowMin, rowMax]);
        }
        ctx.fillStyle = colRing;
        for (let i = 0; i < spans.length; i++) {
          const [dy, x0, x1] = spans[i];
          if (x0 > x1) continue;
          const prev = i > 0 ? spans[i - 1] : [0, 999, -999];
          const next = i < spans.length - 1 ? spans[i + 1] : [0, 999, -999];
          for (let dx = x0; dx <= x1; dx++) {
            const isEdge = (dx === x0 || dx === x1 || dx < prev[1] || dx > prev[2] || dx < next[1] || dx > next[2]);
            if (isEdge) ctx.fillRect(ix + dx, iy + dy, 1, 1);
          }
        }
      }

      function drawPixelOvalShadow(ctx, cx, cy, rx, ry) {
        const useHi = (ctx === wCtx);
        const tCtx = useHi ? hiCtx : ctx;
        const ix = Math.round(cx * (useHi ? RSX : 1));
        const iy = Math.round(cy * (useHi ? RSY : 1));
        const irx = Math.max(2, Math.round(rx * (useHi ? RSX : 1)));
        const iry = Math.max(1, Math.round(ry * (useHi ? RSY : 1)));
        tCtx.fillStyle = 'rgba(10, 24, 32, 0.30)';
        for (let dy = -iry; dy <= iry; dy++) {
          const span = Math.round(irx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (iry * iry + 0.2))));
          for (let dx = -span; dx <= span; dx++) {
            // Bayer-dithered outer shadow rim so shadow looks hand-pixeled!
            const edgeDist = (dx * dx) / (span * span + 1);
            if (edgeDist < 0.62 || BAYER4[(iy + dy) & 3][(ix + dx) & 3] < 0.5) {
              tCtx.fillRect(ix + dx, iy + dy, 1, 1);
            }
          }
        }
      }

      // Authentic 4x4 Bayer Pixel-Dithered Point Light (NEVER washes out crisp dark pixel outlines!)
      function drawBayerPixelLight(ctx, cx, cy, rad, colHex, strength = 0.65) {
        const ix = Math.round(cx), iy = Math.round(cy), ir = Math.max(3, Math.round(rad));
        const r2 = ir * ir;
        ctx.fillStyle = colHex;
        for (let dy = -ir; dy <= ir; dy++) {
          const py = iy + dy;
          if (py < 0 || py >= WORLD_H) continue;
          const bRow = BAYER4[py & 3];
          for (let dx = -ir; dx <= ir; dx++) {
            const d2 = dx * dx + dy * dy;
            if (d2 > r2) continue;
            const px = ix + dx;
            if (px < 0 || px >= WORLD_W) continue;
            const falloff = (1.0 - Math.sqrt(d2) / ir) * strength;
            // Pure sparse pixel-dithered light points -> keeps underlying outlines sharp!
            if (falloff > bRow[px & 3] + 0.12) {
              ctx.fillRect(px, py, 1, 1);
            }
          }
        }
      }

      // Slanted 4x4 Bayer Pixel-Dithered Sunlit Water Shafts from Top Sea Surface!
      // beamList 来自地图布局 decor.sunbeams：[[x0, w, len, phase], ...]
      function drawBayerSunbeams(ctx, t, intensity = 0.38, beamList = []) {
        ctx.fillStyle = 'rgba(224, 255, 248, 0.28)';
        for (let bi = 0; bi < beamList.length; bi++) {
          const bb = beamList[bi];
          const b = Array.isArray(bb) ? { x0: bb[0], w: bb[1], len: bb[2], ph: bb[3] || 0 } : bb;
          const shift = Math.sin(t * 0.7 + b.ph) * 5;
          for (let y = 0; y < b.len; y++) {
            const vFade = (1.0 - y / b.len) * intensity;
            const center = b.x0 + shift + y * 0.28;
            const halfW = b.w * 0.5 * (1 + y * 0.005);
            const xStart = Math.max(0, Math.round(center - halfW));
            const xEnd = Math.min(WORLD_W - 1, Math.round(center + halfW));
            const bRow = BAYER4[y & 3];
            for (let x = xStart; x <= xEnd; x++) {
              const hFade = 1.0 - Math.abs(x - center) / halfW;
              if (vFade * hFade > bRow[x & 3] + 0.06) {
                ctx.fillRect(x, y, 1, 1);
              }
            }
          }
        }
      }

      function drawCrispSpritePx(ctx, img, cx, cy, w, h, flipX = false, alpha = 1) {
        if (!img || !img.complete || !img.naturalWidth) return;
        const useHi = (ctx === wCtx);
        const tCtx = useHi ? hiCtx : ctx;
        const sx = useHi ? RSX : 1;
        const sy = useHi ? RSY : 1;
        const tcx = cx * sx;
        const tcy = cy * sy;
        const dw = Math.max(4, Math.round(w * sx));
        const dh = Math.max(4, Math.round(h * sy));
        const x0 = Math.round(tcx - dw * 0.5);
        const y0 = Math.round(tcy - dh * 0.5);
        tCtx.save();
        tCtx.imageSmoothingEnabled = false;
        if (alpha < 1) tCtx.globalAlpha = alpha;
        if (flipX) {
          tCtx.translate(Math.round(tcx), y0);
          tCtx.scale(-1, 1);
          tCtx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
        } else {
          tCtx.drawImage(img, x0, y0, dw, dh);
        }
        tCtx.restore();
      }

      function drawSwimmingSpritePx(ctx, img, cx, cy, w, h, t, freq, ampPx, flipX = false) {
        if (!img || !img.complete || !img.naturalWidth) return;
        const useHi = (ctx === wCtx);
        const tCtx = useHi ? hiCtx : ctx;
        const sx = useHi ? RSX : 1;
        const sy = useHi ? RSY : 1;
        const tcx = cx * sx;
        const tcy = cy * sy;
        const dw = Math.max(6, Math.round(w * sx));
        const dh = Math.max(4, Math.round(h * sy));
        const effAmp = ampPx * sy;
        const slices = Math.min(useHi ? 18 : 14, Math.max(6, Math.round(dw / 4)));
        const sw = img.naturalWidth / slices;
        const sliceW = dw / slices;
        tCtx.save();
        tCtx.imageSmoothingEnabled = false;
        tCtx.translate(Math.round(tcx), Math.round(tcy));
        if (flipX) tCtx.scale(-1, 1);
        for (let i = 0; i < slices; i++) {
          const u = i / (slices - 1);
          const tailAmp = (1 - u * 0.72) * effAmp;
          const wave = Math.sin(t * freq - u * 3.6) * 0.78 + Math.sin(t * freq * 1.75 - u * 5.2 + 0.6) * 0.22;
          const wy = Math.round(wave * tailAmp);
          const dx = Math.round(-dw * 0.5 + i * sliceW);
          const nextDx = Math.round(-dw * 0.5 + (i + 1) * sliceW);
          const colW = Math.max(1, nextDx - dx);
          tCtx.drawImage(img, i * sw, 0, sw, img.naturalHeight, dx, Math.round(-dh * 0.5) + wy, colW, dh);
        }
        tCtx.restore();
      }

      /* =====================================================================
       * 7-STAGE ASEPRITE CEL-SHADED + BAYER-DITHERED EVOLVING ORGANISM!
       * ===================================================================== */
      // 程序化画法（不需要图片）；其它 heroForm 当作 IMG_POOL 精灵 key（如 hero_alga）
      const PROC_HERO_FORMS = {
        rna: 1, cell: 1, volvox: 1, pikaia: 1, medusa: 1, tiktaalik: 1,
        kelp: 1, moss: 1, fern: 1, tree: 1, cactus: 1, flytrap: 1,
        lichen: 1, mycelium: 1, mushroom: 1
      };
      // 多细胞团簇按界换配色：动物青绿 / 植物翠绿 / 真菌土黄
      const VOLVOX_PAL = {
        animal: { ring: '#5eead4', hi: '#99f6e4', mid: '#2dd4bf', lo: '#0f766e', dot: '#7c3aed', dotHi: '#f5d0fe', cil: '#ccfbf1', cHi: '#ccfbf1', cMid: '#14b8a6', cLo: '#115e59' },
        plant:  { ring: '#86efac', hi: '#bbf7d0', mid: '#4ade80', lo: '#15803d', dot: '#166534', dotHi: '#fef08a', cil: '#dcfce7', cHi: '#dcfce7', cMid: '#22c55e', cLo: '#14532d' },
        fungi:  { ring: '#fcd34d', hi: '#fef3c7', mid: '#e7c27d', lo: '#a16207', dot: '#7c2d12', dotHi: '#fde68a', cil: '#fef9c3', cHi: '#fef3c7', cMid: '#d4a256', cLo: '#78350f' }
      };

      // 当前要用的主角画法：沿 heroForm -> heroFallback[] 顺序找首个已加载精灵或程序化形态
      function resolveHeroForm(evo) {
        const candidates = [];
        if (evo && evo.heroForm) candidates.push(evo.heroForm);
        if (evo && Array.isArray(evo.heroFallback)) candidates.push(...evo.heroFallback);
        else if (evo && evo.heroFallback) candidates.push(evo.heroFallback);
        for (const c of candidates) {
          if (!c) continue;
          if (PROC_HERO_FORMS[c]) {
            if (c === 'tiktaalik' && !imgReady('tiktaalik')) continue;
            return { form: c, sprite: null };
          }
          if (imgReady(c)) return { form: null, sprite: IMG_POOL[c] };
        }
        const rank = (evo && evo.rank) || 0;
        const form = rank >= 4 ? 'volvox' : (rank >= 1 ? 'cell' : 'rna');
        return { form, sprite: null };
      }

      // 扎根于海底/陆地的植物与真菌程序化像素形象（缺精灵图时的后备，带 1px 深色描边）
      function drawProceduralFloraOrFungi(ctx, form, cx, cy, t, recoilBoost) {
        const sc = Math.max(0.85, Math.min(1.25, recoilBoost || 1));
        if (form === 'kelp') {
          drawPixelOvalShadow(ctx, cx, cy + 19, 14, 4);
          // 石礁固着器
          drawCelPixelSphere(ctx, cx, cy + 16, 6, '#94a3b8', '#64748b', '#334155', '#0f172a');
          [-8, -2, 4, 9].forEach((ox, idx) => {
            const h = Math.round((24 + (idx % 2) * 8) * sc);
            for (let s = 0; s < h; s++) {
              const sway = Math.sin(t * 1.9 + idx * 1.1 + s * 0.16) * (0.4 + s * 0.14);
              const px = cx + ox + sway;
              const py = cy + 15 - s;
              const bw = s % 5 === 0 ? 4 : 3;
              pxDot(ctx, px - 1, py, '#052e16', bw + 2, 1);
              pxDot(ctx, px, py, s > h * 0.65 ? '#86efac' : (s > h * 0.3 ? '#22c55e' : '#15803d'), bw, 1);
              if (s === Math.round(h * 0.55) || s === Math.round(h * 0.82)) {
                pxDot(ctx, px - 2, py - 1, '#422006', 3, 3);
                pxDot(ctx, px - 1, py, '#fde047', 1, 1);
              }
            }
          });
          return true;
        }
        if (form === 'moss') {
          drawPixelOvalShadow(ctx, cx, cy + 14, 18, 5);
          // 岩石底座 + 绿苔垫
          drawCelPixelSphere(ctx, cx, cy + 10, 12, '#cbd5e1', '#94a3b8', '#475569', '#1e293b', (a) => 12 + Math.cos(a * 2) * 3);
          [[-9, 4, 6], [-2, 1, 7], [6, 3, 6], [11, 7, 5], [-6, 8, 5]].forEach(([dx, dy, r]) => {
            drawCelPixelSphere(ctx, cx + dx, cy + dy, Math.round(r * sc), '#bef264', '#4ade80', '#15803d', '#052e16');
          });
          [-6, 0, 5, 9].forEach((dx, i) => {
            const sw = Math.round(Math.sin(t * 1.6 + i) * 0.8);
            pxDot(ctx, cx + dx + sw, cy - 6, '#14532d', 1, 6);
            pxDot(ctx, cx + dx + sw - 1, cy - 8, '#713f12', 3, 3);
            pxDot(ctx, cx + dx + sw, cy - 7, '#fde047', 1, 1);
          });
          return true;
        }
        if (form === 'fern') {
          drawPixelOvalShadow(ctx, cx, cy + 17, 15, 4);
          drawCelPixelSphere(ctx, cx, cy + 13, 5, '#a16207', '#713f12', '#451a03', '#1c1917');
          const fronds = [[-1.1, 18], [-0.55, 22], [0.05, 24], [0.6, 21], [1.12, 17]];
          fronds.forEach(([ang, len], idx) => {
            const sw = Math.sin(t * 1.6 + idx * 0.9) * 0.05;
            for (let k = 1; k <= Math.round(len * sc); k++) {
              const a = -Math.PI / 2 + ang * (0.6 + k / len * 0.45) + sw;
              const px = cx + Math.cos(a) * k;
              const py = cy + 12 + Math.sin(a) * k;
              pxDot(ctx, px - 1, py - 1, '#052e16', 3, 3);
              pxDot(ctx, px, py, k > len * 0.65 ? '#a3e635' : '#22c55e', 1, 1);
              if (k % 3 === 0 && k > 4 && k < len - 2) {
                const lx = Math.cos(a + 1.4) * 3, ly = Math.sin(a + 1.4) * 3;
                pxDot(ctx, px + lx - 1, py + ly - 1, '#052e16', 3, 2);
                pxDot(ctx, px + lx, py + ly, '#4ade80', 2, 1);
                pxDot(ctx, px - lx - 1, py - ly - 1, '#052e16', 3, 2);
                pxDot(ctx, px - lx, py - ly, '#86efac', 2, 1);
              }
            }
          });
          return true;
        }
        if (form === 'tree') {
          drawPixelOvalShadow(ctx, cx, cy + 19, 17, 5);
          // 树根 + 粗树干
          pxDot(ctx, cx - 10, cy + 14, '#291509', 20, 4);
          pxDot(ctx, cx - 9, cy + 15, '#78350f', 18, 2);
          pxDot(ctx, cx - 5, cy - 2, '#291509', 10, 18);
          pxDot(ctx, cx - 4, cy - 1, '#92400e', 6, 16);
          pxDot(ctx, cx - 3, cy, '#b45309', 2, 14);
          // 分层树冠
          const sw = Math.round(Math.sin(t * 1.1) * 0.6);
          drawCelPixelSphere(ctx, cx - 9 + sw, cy - 5, Math.round(9 * sc), '#86efac', '#22c55e', '#15803d', '#052e16');
          drawCelPixelSphere(ctx, cx + 9 + sw, cy - 4, Math.round(9 * sc), '#86efac', '#22c55e', '#15803d', '#052e16');
          drawCelPixelSphere(ctx, cx + sw, cy - 11, Math.round(11 * sc), '#bef264', '#4ade80', '#16a34a', '#052e16');
          pxDot(ctx, cx - 4 + sw, cy - 14, '#fef08a', 2, 1);
          pxDot(ctx, cx + 5 + sw, cy - 8, '#fde047', 2, 1);
          return true;
        }
        if (form === 'cactus') {
          drawPixelOvalShadow(ctx, cx, cy + 19, 13, 4);
          // 主干 + 左右臂
          pxDot(ctx, cx - 6, cy - 14, '#052e16', 12, 32);
          pxDot(ctx, cx - 5, cy - 13, '#15803d', 10, 30);
          pxDot(ctx, cx - 3, cy - 12, '#4ade80', 4, 28);
          pxDot(ctx, cx - 2, cy - 11, '#86efac', 1, 24);
          // 左臂
          pxDot(ctx, cx - 14, cy - 4, '#052e16', 9, 7);
          pxDot(ctx, cx - 14, cy - 11, '#052e16', 6, 13);
          pxDot(ctx, cx - 13, cy - 10, '#22c55e', 4, 11);
          pxDot(ctx, cx - 10, cy - 3, '#22c55e', 5, 5);
          // 右臂
          pxDot(ctx, cx + 5, cy, '#052e16', 9, 7);
          pxDot(ctx, cx + 8, cy - 8, '#052e16', 6, 14);
          pxDot(ctx, cx + 9, cy - 7, '#22c55e', 4, 12);
          pxDot(ctx, cx + 5, cy + 1, '#15803d', 5, 5);
          // 刺与花朵
          [[-6, -9], [5, -6], [-6, 2], [5, 8], [-14, -7], [13, -4]].forEach(([dx, dy]) => {
            pxDot(ctx, cx + dx, cy + dy, '#fef9c3', 2, 1);
          });
          drawCelPixelSphere(ctx, cx, cy - 16, 3, '#fef08a', '#fb923c', '#e11d48', '#4c0519');
          return true;
        }
        if (form === 'flytrap') {
          drawPixelOvalShadow(ctx, cx, cy + 16, 16, 4);
          // 基座叶
          [[-11, 8], [10, 8], [-6, 12], [6, 12]].forEach(([dx, dy]) => {
            drawCelPixelSphere(ctx, cx + dx, cy + dy, 5, '#bef264', '#4ade80', '#15803d', '#052e16');
          });
          // 三个夹子叶（周期微合）
          const snap = Math.sin(t * 2.4) > 0.86 ? 1 : 0;
          [[-9, -3], [9, -2], [0, -10]].forEach(([dx, dy], idx) => {
            pxDot(ctx, cx + dx * 0.4, cy + dy + 6, '#052e16', 3, 8);
            pxDot(ctx, cx + dx * 0.4 + 1, cy + dy + 6, '#4ade80', 1, 7);
            const openH = snap && idx === 2 ? 3 : 6;
            drawCelPixelSphere(ctx, cx + dx, cy + dy, 6, '#86efac', '#22c55e', '#15803d', '#052e16');
            pxDot(ctx, cx + dx - 4, cy + dy - Math.floor(openH * 0.5), '#be123c', 8, openH);
            pxDot(ctx, cx + dx - 3, cy + dy - 1, '#fda4af', 6, Math.max(1, openH - 2));
            // 边齿
            for (let k = -3; k <= 3; k += 2) {
              pxDot(ctx, cx + dx + k, cy + dy - Math.floor(openH * 0.5) - 1, '#fef9c3', 1, 2);
            }
          });
          return true;
        }
        if (form === 'lichen') {
          drawPixelOvalShadow(ctx, cx, cy + 14, 18, 5);
          drawCelPixelSphere(ctx, cx, cy + 8, 13, '#cbd5e1', '#94a3b8', '#475569', '#1e293b', (a) => 13 + Math.sin(a * 3) * 2);
          [[-8, 3, 6], [2, 1, 7], [9, 6, 5], [-3, 9, 5], [5, 10, 4]].forEach(([dx, dy, r], i) => {
            drawCelPixelSphere(ctx, cx + dx, cy + dy, Math.round(r * sc), '#fef08a', i % 2 ? '#a3e635' : '#d9f99d', '#65a30d', '#365314');
          });
          // 微小杯状子囊盘
          pxDot(ctx, cx - 2, cy - 1, '#b45309', 4, 2);
          pxDot(ctx, cx + 6, cy + 4, '#d97706', 3, 2);
          return true;
        }
        if (form === 'mycelium') {
          drawPixelOvalShadow(ctx, cx, cy + 15, 20, 5);
          // 发光菌丝大网
          const branches = [
            [[-18, 6], [-8, 1], [0, 3], [10, -1], [19, 5]],
            [[-14, -5], [-4, -2], [4, 2], [14, -6]],
            [[-10, 12], [-2, 6], [7, 10], [16, 12]],
            [[0, -10], [0, 3], [-3, 13]]
          ];
          branches.forEach((pts) => {
            for (let i = 0; i < pts.length - 1; i++) {
              const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
              const steps = 12;
              for (let s = 0; s <= steps; s++) {
                const u = s / steps;
                const px = cx + x0 + (x1 - x0) * u;
                const py = cy + y0 + (y1 - y0) * u;
                pxDot(ctx, px - 1, py - 1, '#422006', 3, 3);
                pxDot(ctx, px, py, '#fef3c7', 1, 1);
              }
            }
          });
          // 节点微光脉动
          const pulse = Math.sin(t * 3.0) > 0;
          [[0, 3, 5], [-8, 1, 3], [10, -1, 3], [-4, -2, 3], [7, 10, 3]].forEach(([dx, dy, r], i) => {
            drawCelPixelSphere(ctx, cx + dx, cy + dy, r, '#fef9c3', (pulse && i % 2 === 0) ? '#fde047' : '#f59e0b', '#b45309', '#451a03');
          });
          return true;
        }
        if (form === 'mushroom') {
          drawPixelOvalShadow(ctx, cx, cy + 18, 16, 4);
          // 小副菇
          pxDot(ctx, cx - 12, cy + 6, '#291509', 5, 10);
          pxDot(ctx, cx - 11, cy + 7, '#fef3c7', 3, 8);
          drawCelPixelSphere(ctx, cx - 10, cy + 4, 6, '#fdba74', '#ea580c', '#9a3412', '#431407');
          pxDot(ctx, cx + 8, cy + 8, '#291509', 5, 9);
          pxDot(ctx, cx + 9, cy + 9, '#fef3c7', 3, 7);
          drawCelPixelSphere(ctx, cx + 10, cy + 6, 5, '#fed7aa', '#f97316', '#9a3412', '#431407');
          // 主伞菇
          pxDot(ctx, cx - 4, cy + 1, '#291509', 8, 16);
          pxDot(ctx, cx - 3, cy + 2, '#fef9c3', 6, 14);
          pxDot(ctx, cx - 2, cy + 2, '#ffffff', 2, 12);
          // 伞盖（扁椭圆）
          for (let dy = -11; dy <= 2; dy++) {
            const norm = dy < 0 ? Math.sqrt(Math.max(0, 1 - (dy * dy) / 121)) : 1.0;
            const span = Math.round(14 * sc * norm);
            for (let dx = -span; dx <= span; dx++) {
              const isEdge = (dx === -span || dx === span || dy === -11 || dy === 2);
              pxDot(ctx, cx + dx, cy + dy, isEdge ? '#431407' : (dy < -4 ? '#fb923c' : (dy < 0 ? '#ea580c' : '#fde68a')), 1, 1);
            }
          }
          [[-6, -6], [3, -8], [7, -4], [-2, -3]].forEach(([dx, dy]) => pxDot(ctx, cx + dx, cy + dy, '#fffbeb', 2, 2));
          // 飘散孢子
          for (let k = 0; k < 5; k++) {
            const p = (t * 0.45 + k * 0.2) % 1;
            pxDot(ctx, cx - 12 + k * 6 + Math.sin(t * 2 + k) * 3, cy + 2 + p * 14, '#fef08a', 1, 1);
          }
          return true;
        }
        return false;
      }

      function drawEvolvingPixelOrganism(ctx, cx, cy, t, recoilBoost) {
        const s = state.structures;
        const evo = getEvoStage();
        const showSpecies = evo.showSpecies;
        const shownSpeciesId = evo.speciesId;
        const isEuk = evo.isEuk;
        const isProk = evo.isProk;
        const bob = Math.round(Math.sin(t * 1.85) * 1.8 + Math.sin(t * 3.15 + 0.9) * 0.65);
        const breathSc = 1 + Math.sin(t * 2.1) * 0.016 + Math.cos(t * 3.4) * 0.006;
        const driftX = Math.round(Math.cos(t * 1.15) * 0.75);

        // STAGE 6: 23 Playable PixelOE + Sel-Out Species!（新物种缺图时自动回退到 heroSprite 或对应叶子后备形态）
        if (showSpecies && shownSpeciesId) {
          const spDef = getSpeciesDef(shownSpeciesId);
          const mv = (spDef && spDef.move) || 'land';
          const isSessile = !!(spDef && spDef.sessile) || mv === 'sessile' || mv === 'sessile_water';
          const isAq = mv === 'swim';
          const isFly = mv === 'fly';
          const spSpriteKey = imgReady(shownSpeciesId)
            ? shownSpeciesId
            : (spDef && spDef.heroSprite && imgReady(spDef.heroSprite) ? spDef.heroSprite : null);
          if (spSpriteKey) {
            const spImg = IMG_POOL[spSpriteKey];
            const liveSc = (recoilBoost || 1) * (isSessile ? (1 + Math.sin(t * 1.6) * 0.01) : breathSc);
            const dw = Math.round(spImg.naturalWidth * liveSc);
            const dh = Math.round(spImg.naturalHeight * liveSc);
            const swayX = mv === 'sessile_water' ? Math.round(Math.sin(t * 1.35) * 1.1 + Math.sin(t * 2.4) * 0.35) : (isAq ? driftX : 0);
            const py = cy + (isSessile ? 0 : (isFly ? Math.round(Math.sin(t * 3.0) * 3.2 + Math.sin(t * 5.2) * 0.7) : (isAq ? bob : Math.round(Math.sin(t * 2.1) * 0.7))));
            drawPixelOvalShadow(ctx, cx + swayX, cy + (isFly ? 24 : Math.max(18, Math.round(dh * 0.42))), Math.max(12, Math.round(dw * 0.32)), 4);
            if (isAq) {
              const useHi = (ctx === wCtx);
              const rCtx = useHi ? hiCtx : ctx;
              const rsx = useHi ? RSX : 1;
              const rsy = useHi ? RSY : 1;
              rCtx.fillStyle = 'rgba(204, 251, 241, 0.65)';
              const rw = 18 + Math.round(Math.sin(t * 2.1) * 2.5 + Math.cos(t * 3.5) * 0.8);
              rCtx.fillRect(Math.round((cx + swayX - rw) * rsx), Math.round((cy + 16) * rsy), Math.round(rw * 2 * rsx), Math.max(1, Math.round(rsy)));
            }
            if (isAq || isFly) {
              drawSwimmingSpritePx(ctx, spImg, cx + swayX, py, dw, dh, t, 3.6, 1.4, false);
            } else {
              drawCrispSpritePx(ctx, spImg, cx + swayX, py, dw, dh, false, 1);
            }
            return;
          }
          // 物种精灵尚未加载时：取该物种对应叶子节点的后备形态（确保预览植物/真菌/新动物也能画对）
          const leafNode = LEAF_BY_SPECIES[shownSpeciesId];
          if (leafNode) {
            const leafHf = resolveHeroForm({ heroForm: leafNode.heroForm, heroFallback: leafNode.heroFallback, rank: 5 });
            if (leafHf.sprite) {
              const img = leafHf.sprite;
              const dw = Math.round(img.naturalWidth * recoilBoost);
              const dh = Math.round(img.naturalHeight * recoilBoost);
              drawPixelOvalShadow(ctx, cx, cy + Math.round(dh * 0.45), Math.max(8, Math.round(dw * 0.32)), 4);
              if (isSessile || leafNode.habitat === 'land') {
                drawCrispSpritePx(ctx, img, cx, cy + (isSessile ? 0 : Math.round(Math.sin(t * 1.6) * 0.8)), dw, dh, false, 1);
              } else {
                drawSwimmingSpritePx(ctx, img, cx, cy + bob, dw, dh, t, 3.6, 1.4, false);
              }
              return;
            }
            if (leafHf.form && drawProceduralFloraOrFungi(ctx, leafHf.form, cx, cy, t, recoilBoost)) return;
          }
        }

        const hf = resolveHeroForm(evo);
        const form = hf.form;

        // 美术交付的主角精灵（hero_* key，见设计规格 4.2）
        if (hf.sprite) {
          const img = hf.sprite;
          const dw = Math.round(img.naturalWidth * recoilBoost);
          const dh = Math.round(img.naturalHeight * recoilBoost);
          drawPixelOvalShadow(ctx, cx, cy + Math.round(dh * 0.45), Math.max(8, Math.round(dw * 0.32)), 4);
          if (evo.sessile) {
            const swayX = evo.habitat === 'water' ? Math.round(Math.sin(t * 1.4) * 1.0) : 0;
            drawCrispSpritePx(ctx, img, cx + swayX, cy, dw, dh, false, 1);
          } else if (evo.habitat === 'land') {
            drawCrispSpritePx(ctx, img, cx, cy + Math.round(Math.sin(t * 1.6) * 0.8), dw, dh, false, 1);
          } else {
            drawSwimmingSpritePx(ctx, img, cx, cy + bob, dw, dh, t, 3.6, 1.4, false);
          }
          return;
        }

        // 植物 / 真菌阶段程序化形态（巨藻、苔藓、蕨类、大树、仙人掌、捕蝇草、地衣、菌丝、蘑菇）
        if (drawProceduralFloraOrFungi(ctx, form, cx, cy, t, recoilBoost)) return;

        // STAGE 5: Cambrian Early Tetrapod Fish (68x38 PixelOE Tiktaalik + Fry + Neural Impulses!)
        if (form === 'tiktaalik') {
          drawPixelOvalShadow(ctx, cx, cy + 21, 22, 5);
          const visFry = Math.min(4, s.colony || 0);
          for (let fi = 0; fi < visFry; fi++) {
            const fx = cx - 36 - (fi % 2) * 12 + Math.sin(t * 2.2 + fi) * 3;
            const fy = cy - 11 + fi * 8 + Math.cos(t * 2.7 + fi) * 2;
            drawSwimmingSpritePx(ctx, IMG_POOL.tiktaalik, fx, fy, 26, 15, t + fi, 6.2, 1.2, false);
          }
          const tikSc = (evo.finale ? 1.08 : 1.0) * recoilBoost;
          drawSwimmingSpritePx(ctx, IMG_POOL.tiktaalik, cx, cy + bob, 68 * tikSc, 38 * tikSc, t, 4.8, 2.0, false);
          if ((s.neural || 0) > 0) {
            const pulseIdx = Math.floor((t * 7) % 7);
            const sx = cx - 14 + pulseIdx * 5;
            const sy = cy + bob - 5 + Math.round(Math.sin(pulseIdx) * 1);
            pxDot(ctx, sx, sy, '#fef08a', 2, 1);
            pxDot(ctx, sx + 2, sy - 1, '#5eead4', 1, 1);
          }
          return;
        }

        // STAGE 4: Multicellular Lifeforms (Volvox Rosette vs Radial Medusa vs Segmented Pikaia!)
        if (form === 'volvox' || form === 'medusa' || form === 'pikaia') {
          const py = cy + bob;
          drawPixelOvalShadow(ctx, cx, cy + 22, 19, 5);

          if (form === 'medusa') {
            // 4B: Cel-Shaded Bioluminescent Pixel Medusa!
            const bellW = 16 + Math.min(5, Math.floor((s.colony || 1) * 0.8));
            const bellH = 12;
            const nTent = 6 + Math.min(2, Math.floor((s.colony || 1) * 0.4));
            for (let ti = 0; ti < nTent; ti++) {
              const tx0 = cx - bellW + 4 + (ti / Math.max(1, nTent - 1)) * (bellW * 2 - 8);
              for (let seg = 0; seg < 15; seg++) {
                const tx = tx0 + Math.sin(t * 4.5 - seg * 0.5 + ti) * (1.4 + seg * 0.22);
                const ty = py + 2 + seg * 1.6;
                pxDot(ctx, tx, ty, '#1e1b4b', 2, 1);
                pxDot(ctx, tx, ty, seg % 2 === 0 ? '#67e8f9' : '#c084fc', 1, 1);
              }
            }
            // Cel-shaded + Bayer-dithered Pixel Bell Dome with 1px dark navy Sel-Out!
            for (let dy = -bellH; dy <= 2; dy++) {
              const norm = dy < 0 ? Math.sqrt(Math.max(0, 1 - (dy * dy) / (bellH * bellH))) : 1.0;
              const span = Math.round(bellW * norm * (1 + Math.sin(t * 3.2) * 0.08));
              const pyRow = Math.round(py + dy);
              const bRow = BAYER4[pyRow & 3];
              for (let dx = -span; dx <= span; dx++) {
                const px = Math.round(cx + dx);
                const isRim = (dx === -span || dx === span || dy === -bellH || dy === 2);
                if (isRim) {
                  ctx.fillStyle = '#0f172a';
                } else {
                  const lit = (-0.5 * (dx / bellW) - 0.8 * (dy / bellH)) * 0.5 + 0.5 + (bRow[px & 3] - 0.5) * 0.22;
                  ctx.fillStyle = lit > 0.68 ? '#cffafe' : (lit > 0.36 ? '#38bdf8' : '#0284c7');
                }
                ctx.fillRect(px, pyRow, 1, 1);
              }
            }
            drawCelPixelSphere(ctx, cx, py - 4, 4, '#f5d0fe', '#a855f7', '#6b21a8', '#2e1065');
            pxDot(ctx, cx - 7, py - 3, '#fb923c', 3, 2);
            pxDot(ctx, cx + 5, py - 3, '#fb923c', 3, 2);
            pxDot(ctx, cx - 6, py - 9, '#ffffff', 4, 1);
            return;
          }

          if (form === 'pikaia') {
            // 4C: Cel-Shaded Segmented Cambrian Proto-Chordate (Pikaia Worm!)
            const segCount = 11 + Math.min(3, Math.floor((s.colony || 1) * 0.5));
            for (let i = 0; i < segCount; i++) {
              const u = i / (segCount - 1);
              const sx = cx - 22 + u * 44;
              const sy = py + Math.sin(t * 5.8 - u * 4.2) * (3.6 * (1 - u * 0.55));
              const rSeg = Math.max(3, Math.round(6.8 * Math.sin(Math.PI * (0.14 + u * 0.74))));
              if (i === 0) {
                // Tail fin fan with dark border
                pxDot(ctx, sx - 5, sy - 4, '#0c2832', 4, 9);
                pxDot(ctx, sx - 4, sy - 3, '#5eead4', 3, 7);
              }
              drawCelPixelSphere(
                ctx, sx, sy, rSeg,
                i % 2 === 0 ? '#99f6e4' : '#5eead4',
                i % 2 === 0 ? '#14b8a6' : '#0d9488',
                '#115e59',
                '#0c2832'
              );
              if (i >= 1 && i <= segCount - 2) {
                pxDot(ctx, sx, sy - Math.max(1, rSeg - 2), '#fde047', 2, 1);
              }
              if (i === segCount - 1) {
                // Crisp eyespot + paired sensory antennae
                pxDot(ctx, sx + 1, sy - 3, '#0f172a', 3, 3);
                pxDot(ctx, sx + 2, sy - 3, '#ffffff', 1, 1);
                pxDot(ctx, sx + 5, sy - 4, '#0c2832', 4, 2);
                pxDot(ctx, sx + 5, sy - 3, '#5eead4', 3, 1);
                pxDot(ctx, sx + 5, sy + 2, '#0c2832', 4, 2);
                pxDot(ctx, sx + 5, sy + 2, '#5eead4', 3, 1);
              }
            }
            return;
          }

          // 4A: Cel-Shaded Volvox / Morula Multicellular Rosette Colony!
          const vp = VOLVOX_PAL[evo.kingdom] || VOLVOX_PAL.animal;
          const nCells = Math.min(8, 3 + (s.colony || 1));
          const colR = 13 + Math.min(5, s.colony || 1);
          drawPixelRing(ctx, cx, py, colR + 5, vp.ring);
          for (let ci = 0; ci < nCells; ci++) {
            const ang = t * 0.5 + (ci / nCells) * Math.PI * 2;
            const dcx = cx + Math.cos(ang) * (colR * 0.64);
            const dcy = py + Math.sin(ang) * (colR * 0.56);
            drawCelPixelSphere(ctx, dcx, dcy, 6, vp.hi, vp.mid, vp.lo, '#0c2832');
            pxDot(ctx, dcx - 1, dcy - 1, vp.dot, 3, 3);
            pxDot(ctx, dcx, dcy - 1, vp.dotHi, 1, 1);
            const cilX = dcx + Math.cos(ang + Math.sin(t * 9 + ci) * 0.3) * 8;
            const cilY = dcy + Math.sin(ang + Math.sin(t * 9 + ci) * 0.3) * 8;
            pxDot(ctx, cilX, cilY, vp.cil, 2, 1);
          }
          drawCelPixelSphere(ctx, cx, py, 7, vp.cHi, vp.cMid, vp.cLo, '#0c2832');
          drawCelPixelSphere(ctx, cx, py, 3, '#f5d0fe', '#8b5cf6', '#581c87', '#2e1065');
          return;
        }

        // STAGE 0: Naked Primordial RNA Double-Helix Cluster (Before Membrane!)
        if (form === 'rna') {
          const py = cy + bob;
          drawPixelOvalShadow(ctx, cx, cy + 15, 11, 3);
          for (let i = -12; i <= 12; i++) {
            const px = cx + i;
            const yA = py + Math.round(Math.sin(t * 4.2 + i * 0.38) * 5.0);
            const yB = py + Math.round(Math.sin(t * 4.2 + i * 0.38 + Math.PI) * 5.0);
            if (i % 3 === 0) {
              const topY = Math.min(yA, yB), botY = Math.max(yA, yB);
              ctx.fillStyle = '#d97706';
              ctx.fillRect(Math.round(px), topY, 1, Math.max(1, botY - topY));
            }
            pxDot(ctx, px, yA - 1, '#0c2832', 2, 3);
            pxDot(ctx, px, yA, '#22d3ee', 2, 1);
            pxDot(ctx, px, yB - 1, '#451a03', 2, 3);
            pxDot(ctx, px, yB, '#fbbf24', 2, 1);
          }
          for (let d = 0; d < 4; d++) {
            const da = t * 1.8 + d * 1.57;
            drawCelPixelSphere(ctx, cx + Math.cos(da) * 15, py + Math.sin(da) * 8, 2, '#fef08a', '#f59e0b', '#b45309', '#451a03');
          }
          return;
        }

        // STAGES 1, 2 & 3: Cel-Shaded Single Cell (Protocell -> Prokaryote -> Eukaryote!)
        const py = cy + bob;
        const baseR = (isEuk ? 18 : (isProk ? 15 : 13)) + Math.min(6, Math.floor((s.membrane || 0) * 0.65));
        const R = baseR * recoilBoost * breathSc;
        drawPixelOvalShadow(ctx, cx, cy + R + 6, R * 0.85, 4);

        // (A) Outlined Pixel Whip Flagella & Cilia
        if ((s.flagellum || 0) > 0 || state.techs.motility) {
          const nFlag = Math.min(4, Math.max(1, s.flagellum || 1));
          for (let fi = 0; fi < nFlag; fi++) {
            const yOff = (fi - (nFlag - 1) * 0.5) * 5;
            for (let seg = 0; seg < 14; seg++) {
              const fx = cx - R - seg * 2.0;
              const wave = Math.sin(t * 7.8 - seg * 0.52 + fi * 1.4) * 0.8 + Math.sin(t * 12.2 - seg * 0.85 + fi) * 0.2;
              const fy = py + yOff + wave * (1.35 + seg * 0.26);
              pxDot(ctx, fx, fy - 1, '#0c2832', 2, 3);
              pxDot(ctx, fx, fy, seg % 2 === 0 ? '#99f6e4' : '#14b8a6', 2, 1);
            }
          }
          if ((s.flagellum || 0) >= 3) {
            for (let ci = 0; ci < 12; ci++) {
              const ca = (ci / 12) * Math.PI * 2 + Math.sin(t * 8.4 + ci) * 0.12;
              pxDot(ctx, cx + Math.cos(ca) * (R + 2), py + Math.sin(ca) * (R + 2), '#ccfbf1', 2, 1);
            }
          }
        }

        // (B) Chemosynthesis Energy Stream from Hydrothermal Vents
        const chemoSrc = (getActiveLayout().decor || {}).chemoSource;
        if (hasMut('chemosynthesis') && chemoSrc) {
          const [chx, chy] = chemoSrc;
          for (let k = 0; k < 7; k++) {
            const prog = ((t * 0.65 + k / 7) % 1);
            const ex = chx + prog * (cx - chx - R);
            const ey = chy + prog * (py - chy) + Math.sin(prog * 9 + t * 4) * 4;
            pxDot(ctx, ex, ey, k % 2 === 0 ? '#fde047' : '#5eead4', 2, 1);
          }
        }

        // (C) Cel-Shaded + Bayer-Dithered Cell Body!
        const wobbleFn = (ang) => {
          if (hasMut('silicate_wall')) {
            const cos8 = Math.cos(((ang % (Math.PI / 4)) + Math.PI / 4) % (Math.PI / 4) - Math.PI / 8);
            return (R * 0.94) / Math.max(0.88, cos8);
          }
          if (hasMut('fluid_membrane')) {
            return R + Math.sin(ang * 3 + t * 2.8) * 1.9 + Math.cos(ang * 2 - t * 1.9) * 1.2 + Math.sin(ang * 5 + t * 1.5) * 0.4;
          }
          return R + Math.sin(ang * 2 + t * 2.0) * 0.55 + Math.cos(ang * 3 - t * 1.35) * 0.25;
        };

        drawCelPixelSphere(
          ctx, cx, py, R,
          hasMut('silicate_wall') ? '#ccfbf1' : '#5eead4',
          isEuk ? '#14b8a6' : '#2dd4bf',
          '#0f766e',
          '#0c2832',
          wobbleFn
        );
        // Inner dark cytoplasm well for clear organelle readability!
        drawCelPixelSphere(
          ctx, cx, py, Math.max(5, R - 3),
          '#14b8a6', '#0d9488', '#115e59',
          '#ccfbf1',
          (a) => wobbleFn(a) - 3.0
        );

        // Silicate Armor Radiating Outlined Crystal Spikes!
        if (hasMut('silicate_wall')) {
          for (let k = 0; k < 8; k++) {
            const sa = (k / 8) * Math.PI * 2 + t * 0.2;
            for (let sp = 1; sp <= 4; sp++) {
              const sx = cx + Math.cos(sa) * (R + sp);
              const sy = py + Math.sin(sa) * (R + sp);
              pxDot(ctx, sx - 1, sy - 1, '#0c2832', 3, 3);
              pxDot(ctx, sx, sy, sp >= 3 ? '#ffffff' : '#99f6e4', 1, 1);
            }
          }
        }

        // Heterotrophy (异养吞食) Chomping Outlined Pseudopod Jaws!
        if (hasMut('heterotrophy')) {
          const jawOpen = 0.25 + Math.abs(Math.sin(t * 3.8)) * 0.40;
          for (let step = 0; step < 6; step++) {
            [-jawOpen, jawOpen].forEach((ang) => {
              const jx = cx + Math.cos(ang) * (R - 1 + step * 1.2);
              const jy = py + Math.sin(ang) * (R - 1 + step * 1.2);
              pxDot(ctx, jx - 1, jy - 1, '#0c2832', 4, 4);
              pxDot(ctx, jx, jy, step >= 4 ? '#fda4af' : '#5eead4', 2, 2);
            });
          }
        }

        if (hasMut('chemosynthesis')) {
          for (let k = 0; k < 8; k++) {
            const ha = t * 1.4 + (k / 8) * Math.PI * 2;
            pxDot(ctx, cx + Math.cos(ha) * (R + 3), py + Math.sin(ha) * (R + 3), k % 2 === 0 ? '#fde047' : '#67e8f9', 2, 2);
          }
        }

        // (D) Outlined Cel-Shaded Internal Organelles (gentler multi-harmonic orbit)!
        // 1. Emerald Metabolic Organelles (细胞器)
        const nOrg = Math.min(6, s.organelle || 0);
        for (let oi = 0; oi < nOrg; oi++) {
          const oa = t * 0.68 + oi * 1.05 + Math.sin(t * 0.9 + oi) * 0.14;
          const orad = R * (0.47 + (oi % 2) * 0.14 + Math.sin(t * 1.3 + oi * 1.7) * 0.04);
          const ox = Math.round(cx + Math.cos(oa) * orad);
          const oy = Math.round(py + Math.sin(oa) * orad);
          pxDot(ctx, ox - 1, oy - 1, '#064e3b', 4, 4);
          pxDot(ctx, ox, oy, '#4ade80', 2, 2);
          pxDot(ctx, ox, oy, '#dcfce7', 1, 1);
        }

        // 2. Orange Ribosome Granules (核糖体)
        const nRibo = Math.min(7, s.ribosome || (state.techs.rna_translation ? 2 : 0));
        for (let ri = 0; ri < nRibo; ri++) {
          const ra = -t * 0.55 + ri * 0.92 + 0.5;
          const rrad = R * (0.36 + (ri % 3) * 0.14 + Math.cos(t * 1.1 + ri) * 0.03);
          pxDot(ctx, cx + Math.cos(ra) * rrad, py + Math.sin(ra) * rrad, ri % 2 === 0 ? '#fb923c' : '#fde047', 2, 1);
        }

        // 3. Outlined Orange Bean Mitochondria with Yellow Pixel Cristae (线粒体)
        const nMito = Math.min(5, s.mitochondria || (state.techs.aerobic_respiration ? 1 : 0));
        for (let mi = 0; mi < nMito; mi++) {
          const ma = t * 0.48 + (mi / Math.max(1, nMito)) * Math.PI * 2 + Math.sin(t * 0.75 + mi) * 0.12;
          const mx = Math.round(cx + Math.cos(ma) * (R * 0.55));
          const my = Math.round(py + Math.sin(ma) * (R * 0.50));
          pxDot(ctx, mx - 3, my - 2, '#431407', 6, 4);
          pxDot(ctx, mx - 2, my - 1, '#fb923c', 4, 2);
          pxDot(ctx, mx - 1, my - 1, '#fef08a', 2, 1);
        }

        // 4. Genetic Core (RNA Strand -> Golden Plasmid Ring -> Cel-Shaded Purple Eukaryotic Nucleus!)
        if (isEuk) {
          const nR = 5 + Math.min(4, Math.floor((s.nucleus || 1) * 0.55));
          pxDot(ctx, cx - nR - 2, py - 3, '#ddd6fe', 1, 6);
          pxDot(ctx, cx + nR + 2, py - 3, '#ddd6fe', 1, 6);
          drawCelPixelSphere(ctx, cx, py, nR, '#ddd6fe', '#8b5cf6', '#5b21b6', '#2e1065');
          pxDot(ctx, cx - 1, py - 2, '#fdf4ff', 2, 2);
        } else if (isProk) {
          for (let d = 0; d < 10; d++) {
            const da = t * 0.95 + (d / 10) * Math.PI * 2;
            pxDot(ctx, cx + Math.cos(da) * 5.0, py + Math.sin(da) * 4.2, d % 2 === 0 ? '#fbbf24' : '#fef08a', 2, 1);
          }
        } else {
          for (let rx = -6; rx <= 6; rx++) {
            pxDot(ctx, cx + rx, py + Math.sin(t * 3.4 + rx * 0.6) * 2.5, rx % 2 === 0 ? '#67e8f9' : '#fde047', 1, 2);
          }
        }

        // 界分叉后的细胞小标记：植物 = 绿色叶绿体，真菌 = 土黄色几丁质壁
        if (evo.kingdom === 'plant') {
          for (let k = 0; k < 4; k++) {
            const ka = -t * 0.38 + k * 1.57 + 0.8;
            const kx = Math.round(cx + Math.cos(ka) * R * 0.42);
            const ky = Math.round(py + Math.sin(ka) * R * 0.40);
            pxDot(ctx, kx - 2, ky - 1, '#14532d', 5, 3);
            pxDot(ctx, kx - 1, ky, '#4ade80', 3, 1);
          }
        } else if (evo.kingdom === 'fungi') {
          drawPixelRing(ctx, cx, py, R + 2, '#d6b37a');
        }

        // Crisp specular highlight arc + subtle gliding membrane shimmer
        pxDot(ctx, cx - Math.round(R * 0.50), py - Math.round(R * 0.58), '#ffffff', 3, 1);
        pxDot(ctx, cx - Math.round(R * 0.62), py - Math.round(R * 0.45), '#ffffff', 1, 2);
        for (let sh = 0; sh < 2; sh++) {
          const sa = t * 0.85 + sh * Math.PI;
          const sr = wobbleFn(sa) - 1.5;
          if (Math.sin(t * 2.6 + sh * 2.1) > -0.25) {
            pxDot(ctx, cx + Math.cos(sa) * sr, py + Math.sin(sa) * sr, '#f0fdfa', 1, 1);
          }
        }

        // 5. External Patrolling Emerald Lysosome Defense Orbs (溶酶体)
        const visLyso = Math.min(4, s.lysosome || 0);
        for (let li = 0; li < visLyso; li++) {
          const la = -t * 1.25 + (li / Math.max(1, visLyso)) * Math.PI * 2;
          const lx = Math.round(cx + Math.cos(la) * (R + 6));
          const ly = Math.round(py + Math.sin(la) * (R * 0.74 + 4));
          drawCelPixelSphere(ctx, lx, ly, 3, '#ffe4e6', '#fb7185', '#be123c', '#4c0519');
        }
      }

      /* =====================================================================
       * 4B. 细胞内部视图：点击主角 → 放大动画切入 → 按实际数量绘制各种细胞器
       *     同样使用 416×234 原生像素画布 + 4×4 Bayer 抖动 + 1px 深色描边
       * ===================================================================== */
      const cellCanvas = document.createElement('canvas');
      cellCanvas.width = WORLD_W;
      cellCanvas.height = WORLD_H;
      const cCtx = cellCanvas.getContext('2d');
      cCtx.imageSmoothingEnabled = false;
      const cellMaskCanvas = document.createElement('canvas');
      cellMaskCanvas.width = WORLD_W;
      cellMaskCanvas.height = WORLD_H;
      const cellMaskCtx = cellMaskCanvas.getContext('2d');
      let cellBgImage = null, cellBgBuf = null;
      let cellMaskImage = null, cellMaskBuf = null;

      const CELL_CX = 208, CELL_CY = 121, CELL_RX = 166, CELL_RY = 90;
      const CELL_ENTER_SEC = 1.05;
      const CELL_EXIT_SEC = 0.85;
      const CELL_DIVE_ZOOM = 5.5;
      const cellView = {
        mode: 'world',     // world | enter | cell | exit
        prog: 0,
        savedCam: null,
        hits: [],
        reps: {},
        bursts: [],
        hoverId: null,
        phagePos: null
      };

      function hexU32(hex) {
        const n = parseInt(hex.slice(1), 16);
        const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
        return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
      }
      const CELL_PAL = {
        waterA: hexU32('#0e3540'), waterB: hexU32('#134a57'), waterC: hexU32('#1a5f6d'),
        cytoHi: hexU32('#b4eee0'), cytoMid: hexU32('#93ddcc'), cytoLo: hexU32('#74c8b8'), cytoDeep: hexU32('#5aaea0'),
        outline: hexU32('#0c2832'), head: hexU32('#e6fffa'), tail: hexU32('#3fb3a3'), inner: hexU32('#2b7d73'),
        siHead: hexU32('#f8fffe'), siTail: hexU32('#9fd8cf'),
        nbHi: hexU32('#7fcfc0'), nbLo: hexU32('#5fb3a5'), nbEdge: hexU32('#d5f7ef'),
        // Plant cell interior palette (botanical cellulose wall + bright jade cytoplasm)
        pBgA: hexU32('#103020'), pBgB: hexU32('#16412b'), pBgC: hexU32('#1e5438'),
        pWallOut: hexU32('#092214'), pWallHi: hexU32('#86efac'), pWallMid: hexU32('#3f8f4e'), pWallLo: hexU32('#266335'), pWallIn: hexU32('#144023'),
        pCytoHi: hexU32('#d2f6cf'), pCytoMid: hexU32('#b2e8b4'), pCytoLo: hexU32('#92d69a'), pCytoDeep: hexU32('#75bf84'),
        pNbHi: hexU32('#7fc988'), pNbLo: hexU32('#5ca868'), pNbEdge: hexU32('#bbf7d0'),
        // Fungi cell interior palette (warm ochre chitin wall + cream-amber cytoplasm)
        fBgA: hexU32('#221710'), fBgB: hexU32('#312116'), fBgC: hexU32('#402c1e'),
        fWallOut: hexU32('#231105'), fWallHi: hexU32('#f4d6a0'), fWallMid: hexU32('#c88d43'), fWallLo: hexU32('#925b1f'), fWallIn: hexU32('#5c330d'),
        fCytoHi: hexU32('#f7e8c9'), fCytoMid: hexU32('#e8d2a6'), fCytoLo: hexU32('#d4b987'), fCytoDeep: hexU32('#bd9f6b'),
        fNbHi: hexU32('#d8b884'), fNbLo: hexU32('#b5925d'), fNbEdge: hexU32('#fde68a')
      };
      // 多细胞阶段：画面边缘露出的相邻细胞
      const CELL_NEIGHBORS = [
        { x: -58, y: 40,  r: 92 },
        { x: 474, y: 196, r: 90 },
        { x: 470, y: 22,  r: 80 },
        { x: -50, y: 214, r: 86 },
        { x: 208, y: 300, r: 82 },
        { x: 150, y: -62, r: 76 }
      ];

      const easeInCubic = (x) => x * x * x;
      const easeOutCubic = (x) => 1 - Math.pow(1 - x, 3);
      const easeInOutQuad = (x) => (x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2);
      const clamp01 = (x) => Math.max(0, Math.min(1, x));

      function cellHash(i, salt) {
        let h = (Math.imul(i + 1, 374761393) ^ Math.imul(salt + 7, 668265263)) | 0;
        h = Math.imul(h ^ (h >>> 13), 1274126177);
        return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
      }

      // 细胞轮廓（归一化半径）：植物 = 六边形纤维素壁；真菌 = 坚韧圆角几丁质壁；硅质硬壳 = 八角晶壳；柔软薄皮 = 缓慢蠕动
      function cellShapeEdge(ang, t, kingdom = null) {
        const k = kingdom || getEvoStage().kingdom;
        if (k === 'plant') {
          const seg = Math.PI / 3;
          const a = ((ang % seg) + seg) % seg - seg / 2;
          return 0.96 / Math.cos(a * 0.80);
        }
        if (k === 'fungi') {
          return 1.0 + Math.cos(ang * 2) * 0.025;
        }
        if (hasMut('silicate_wall')) {
          const seg = Math.PI / 4;
          const a = ((ang % seg) + seg) % seg - seg / 2;
          return 0.97 / Math.cos(a);
        }
        if (hasMut('fluid_membrane')) {
          return 1 + Math.sin(ang * 3 + t * 1.45) * 0.032 + Math.cos(ang * 5 - t * 1.05) * 0.018 + Math.sin(ang * 2 + t * 0.7) * 0.008;
        }
        return 1 + Math.sin(ang * 2 + t * 1.05) * 0.013 + Math.cos(ang * 3 - t * 0.75) * 0.006;
      }

      // 细胞膜上某个角度的像素坐标；inset > 0 往里缩，< 0 往外推
      function cellEdgePoint(ang, t, inset, kingdom = null) {
        const e = cellShapeEdge(ang, t, kingdom);
        const c = Math.cos(ang), s = Math.sin(ang);
        const localR = Math.hypot(c * CELL_RX, s * CELL_RY);
        const k = e - (inset || 0) / localR;
        return { x: CELL_CX + c * CELL_RX * k, y: CELL_CY + s * CELL_RY * k };
      }

      // 在细胞内取一个固定的随机位置（同一序号每帧位置不变），尽量避开细胞核与中央液泡
      function cellSpot(i, salt, rMin, rMax, avoid, avoid2 = null) {
        let p = null;
        for (let tries = 0; tries < 12; tries++) {
          const u = cellHash(i * 7 + tries * 131, salt);
          const v = cellHash(i * 13 + tries * 71, salt + 101);
          const r = Math.sqrt(rMin * rMin + u * (rMax * rMax - rMin * rMin));
          const a = v * Math.PI * 2;
          p = { x: CELL_CX + Math.cos(a) * CELL_RX * r, y: CELL_CY + Math.sin(a) * CELL_RY * r, a };
          const ok1 = !avoid || Math.hypot((p.x - avoid.x) * 0.9, p.y - avoid.y) > avoid.r;
          const ok2 = !avoid2 || Math.hypot((p.x - avoid2.x) / (avoid2.rx || avoid2.r), (p.y - avoid2.y) / (avoid2.ry || avoid2.r)) > 1.08;
          if (ok1 && ok2) return p;
        }
        return p;
      }

      function getCellFeatures() {
        const evo = getEvoStage();
        return {
          s: state.structures,
          showSpecies: evo.showSpecies,
          isVert: evo.isVert,
          isMulti: evo.isMulti,
          isEuk: evo.isEuk,
          isProk: evo.isProk,
          hasMembrane: evo.hasMembrane,
          kingdom: evo.kingdom,
          title: evo.cellTitle
        };
      }

      function getCellViewTitle() {
        return getCellFeatures().title;
      }

      // 背景层：环境底色 + 相邻细胞 +（植物纤维素壁/真菌几丁质壁）+ 磷脂双层膜 + 细胞质（逐像素 Bayer 抖动）
      function paintCellBackdrop(t, f) {
        if (!cellBgImage) {
          cellBgImage = cCtx.createImageData(WORLD_W, WORLD_H);
          cellBgBuf = new Uint32Array(cellBgImage.data.buffer);
        }
        const P = CELL_PAL;
        const buf = cellBgBuf;
        const isPlant = f.kingdom === 'plant' && f.hasMembrane;
        const isFungi = f.kingdom === 'fungi' && f.hasMembrane;
        const silicate = hasMut('silicate_wall') && !isPlant && !isFungi;
        const layers = 1 + Math.min(3, Math.floor((f.s.membrane || 0) / 5));
        const memBand = 1 + layers * 2;
        const wallBand = isPlant ? 8 : (isFungi ? 7 : 0);
        const totalEdgeBand = wallBand + memBand;
        const multiCount = (f.s.colony || 0) + (f.s.ani_body || 0) + (f.s.plt_wall || 0) + (f.s.fng_chitin || 0)
          + (f.s.land_skeleton || 0) + (f.s.sea_heart || 0) + (f.s.plt_canopy || 0) + (f.s.fng_fruiting || 0);
        const nbCount = f.isMulti ? Math.min(CELL_NEIGHBORS.length, Math.max(2, multiCount)) : 0;

        const bgA = isPlant ? P.pBgA : (isFungi ? P.fBgA : P.waterA);
        const bgB = isPlant ? P.pBgB : (isFungi ? P.fBgB : P.waterB);
        const bgC = isPlant ? P.pBgC : (isFungi ? P.fBgC : P.waterC);
        const cytoHi = isPlant ? P.pCytoHi : (isFungi ? P.fCytoHi : P.cytoHi);
        const cytoMid = isPlant ? P.pCytoMid : (isFungi ? P.fCytoMid : P.cytoMid);
        const cytoLo = isPlant ? P.pCytoLo : (isFungi ? P.fCytoLo : P.cytoLo);
        const cytoDeep = isPlant ? P.pCytoDeep : (isFungi ? P.fCytoDeep : P.cytoDeep);
        const nbHi = isPlant ? P.pNbHi : (isFungi ? P.fNbHi : P.nbHi);
        const nbLo = isPlant ? P.pNbLo : (isFungi ? P.fNbLo : P.nbLo);
        const nbEdge = isPlant ? P.pNbEdge : (isFungi ? P.fNbEdge : P.nbEdge);
        const outCol = isPlant ? P.pWallOut : (isFungi ? P.fWallOut : P.outline);

        for (let y = 0; y < WORLD_H; y++) {
          const bRow = BAYER4[y & 3];
          const ny = (y - CELL_CY) / CELL_RY;
          const rowBase = y * WORLD_W;
          for (let x = 0; x < WORLD_W; x++) {
            const bay = bRow[x & 3];
            const nx = (x - CELL_CX) / CELL_RX;
            const d = Math.sqrt(nx * nx + ny * ny);
            let col = 0;
            let edge = 1;
            if (f.hasMembrane && d > 0.78 && d < 1.24) edge = cellShapeEdge(Math.atan2(ny, nx), t, f.kingdom);
            if (!f.hasMembrane || d > edge) {
              for (let k = 0; k < nbCount; k++) {
                const nb = CELL_NEIGHBORS[k];
                const ddx = x - nb.x, ddy = y - nb.y;
                const d2 = ddx * ddx + ddy * ddy;
                if (d2 <= nb.r * nb.r) {
                  const dd = Math.sqrt(d2);
                  const kk = nb.r - dd;
                  if (kk < 1) col = outCol;
                  else if (isPlant && kk < 6) col = (kk < 3 ? P.pWallMid : P.pWallHi);
                  else if (isFungi && kk < 5) col = (kk < 3 ? P.fWallMid : P.fWallHi);
                  else if (kk < 3) col = nbEdge;
                  else if (kk < 4) col = P.inner;
                  else col = (bay > 0.5 + (dd / nb.r - 0.6)) ? nbHi : nbLo;
                  break;
                }
              }
              if (!col) {
                const v = 1 - y / WORLD_H + (bay - 0.5) * 0.3;
                col = v > 0.68 ? bgC : (v > 0.36 ? bgB : bgA);
              }
            } else {
              const inv = d > 0.0001 ? 1 / d : 0;
              const localR = d > 0.0001 ? Math.hypot(nx * inv * CELL_RX, ny * inv * CELL_RY) : CELL_RY;
              const k = (edge - d) * localR;
              if (k < 1) col = outCol;
              else if (isPlant && k < wallBand) {
                if (k >= wallBand - 1) col = P.pWallIn;
                else {
                  const litW = (-0.5 * nx - 0.7 * ny) * 0.45 + 0.52 + (bay - 0.5) * 0.30;
                  col = litW > 0.66 ? P.pWallHi : (litW > 0.34 ? P.pWallMid : P.pWallLo);
                }
              } else if (isFungi && k < wallBand) {
                if (k >= wallBand - 1) col = P.fWallIn;
                else {
                  const litW = (-0.5 * nx - 0.7 * ny) * 0.42 + 0.50 + (bay - 0.5) * 0.32;
                  col = litW > 0.64 ? P.fWallHi : (litW > 0.34 ? P.fWallMid : P.fWallLo);
                }
              } else if (k < totalEdgeBand) {
                const row = Math.floor(k - wallBand - 1);
                col = (row % 2 === 0) ? (silicate ? P.siHead : P.head) : (silicate ? P.siTail : P.tail);
              } else if (k < totalEdgeBand + 1) col = P.inner;
              else {
                const lit = (-0.5 * nx - 0.75 * ny) * 0.32 + 0.56 - Math.max(0, d - 0.72) * 0.9 + (bay - 0.5) * 0.24;
                col = lit > 0.72 ? cytoHi : (lit > 0.47 ? cytoMid : (lit > 0.24 ? cytoLo : cytoDeep));
              }
            }
            buf[rowBase + x] = col;
          }
        }
        cCtx.putImageData(cellBgImage, 0, 0);
        return { layers, memBand, wallBand, totalEdgeBand, nbCount };
      }

      // 胶囊形细胞器（线粒体 / 细菌），带 1px 描边与可选的内嵴
      function drawPixelCapsule(ctx, cx, cy, len, rad, ang, colHi, colMid, colLo, colBorder, cristaeCol) {
        const ca = Math.cos(ang), sa = Math.sin(ang);
        const half = Math.max(0, len * 0.5 - rad);
        const ext = Math.ceil(len * 0.5 + 2);
        const ix = Math.round(cx), iy = Math.round(cy);
        const inside = (px, py) => {
          const dx = px - cx, dy = py - cy;
          const u = dx * ca + dy * sa, v = -dx * sa + dy * ca;
          const uu = Math.max(-half, Math.min(half, u));
          return (u - uu) * (u - uu) + v * v <= rad * rad;
        };
        for (let py = iy - ext; py <= iy + ext; py++) {
          const bRow = BAYER4[py & 3];
          for (let px = ix - ext; px <= ix + ext; px++) {
            if (!inside(px, py)) continue;
            if (!inside(px - 1, py) || !inside(px + 1, py) || !inside(px, py - 1) || !inside(px, py + 1)) {
              ctx.fillStyle = colBorder;
              ctx.fillRect(px, py, 1, 1);
              continue;
            }
            const dx = px - cx, dy = py - cy;
            const u = dx * ca + dy * sa, v = -dx * sa + dy * ca;
            if (cristaeCol && Math.abs(v) < rad - 1.2 && Math.abs(u) < half + rad - 2.5) {
              const zig = Math.round(u + (v > 0 ? 1 : 0));
              if (((zig % 4) + 4) % 4 === 0) {
                ctx.fillStyle = cristaeCol;
                ctx.fillRect(px, py, 1, 1);
                continue;
              }
            }
            const lit = (-0.6 * (dx / ext) - 0.8 * (dy / ext)) * 0.6 + 0.5 + (bRow[px & 3] - 0.5) * 0.25;
            ctx.fillStyle = lit > 0.66 ? colHi : (lit > 0.36 ? colMid : colLo);
            ctx.fillRect(px, py, 1, 1);
          }
        }
      }

      // 植物专属：叶绿体（翠绿椭圆 + 1px 深绿描边 + 内部叠层类囊体片层）
      function drawPixelChloroplast(ctx, cx, cy, ang) {
        const ca = Math.cos(ang), sa = Math.sin(ang);
        const rx = 8.5, ry = 4.6;
        const ext = 10;
        const ix = Math.round(cx), iy = Math.round(cy);
        const inside = (px, py) => {
          const dx = px - cx, dy = py - cy;
          const u = (dx * ca + dy * sa) / rx;
          const v = (-dx * sa + dy * ca) / ry;
          return u * u + v * v <= 1;
        };
        for (let py = iy - ext; py <= iy + ext; py++) {
          const bRow = BAYER4[py & 3];
          for (let px = ix - ext; px <= ix + ext; px++) {
            if (!inside(px, py)) continue;
            if (!inside(px - 1, py) || !inside(px + 1, py) || !inside(px, py - 1) || !inside(px, py + 1)) {
              ctx.fillStyle = '#052e16';
              ctx.fillRect(px, py, 1, 1);
              continue;
            }
            const dx = px - cx, dy = py - cy;
            const u = dx * ca + dy * sa;
            const v = -dx * sa + dy * ca;
            // 类囊体基粒条纹（3 组横向叠片）
            if (Math.abs(v) < 2.4 && (Math.abs(u + 3.4) < 1.3 || Math.abs(u) < 1.4 || Math.abs(u - 3.4) < 1.3)) {
              ctx.fillStyle = Math.round(v) % 2 === 0 ? '#14532d' : '#86efac';
              ctx.fillRect(px, py, 1, 1);
              continue;
            }
            const lit = (-0.55 * (dx / rx) - 0.75 * (dy / ry)) * 0.5 + 0.52 + (bRow[px & 3] - 0.5) * 0.22;
            ctx.fillStyle = lit > 0.68 ? '#bbf7d0' : (lit > 0.36 ? '#22c55e' : '#15803d');
            ctx.fillRect(px, py, 1, 1);
          }
        }
      }

      // 植物专属：中央大液泡（1px 液泡膜描边 + 4x4 Bayer 棋盘格晶莹水感）
      function drawPlantCentralVacuole(ctx, cx, cy, rx, ry, t) {
        const ix = Math.round(cx), iy = Math.round(cy);
        const inside = (px, py) => {
          const dx = (px - cx) / rx;
          const dy = (py - cy) / ry;
          const ang = Math.atan2(dy, dx);
          const wob = 1 + Math.sin(ang * 3 + t * 0.7) * 0.04 + Math.cos(ang * 2 - t * 0.5) * 0.03;
          return dx * dx + dy * dy <= wob * wob;
        };
        for (let py = iy - ry - 4; py <= iy + ry + 4; py++) {
          const bRow = BAYER4[py & 3];
          for (let px = ix - rx - 4; px <= ix + rx + 4; px++) {
            if (!inside(px, py)) continue;
            if (!inside(px - 1, py) || !inside(px + 1, py) || !inside(px, py - 1) || !inside(px, py + 1)) {
              ctx.fillStyle = '#0f766e';
              ctx.fillRect(px, py, 1, 1);
              continue;
            }
            const nx = (px - cx) / rx, ny = (py - cy) / ry;
            const edgeD = Math.sqrt(nx * nx + ny * ny);
            const lit = (-0.55 * nx - 0.75 * ny) * 0.45 + 0.55 + (bRow[px & 3] - 0.5) * 0.28;
            // Bayer 稀疏透明质感：保留少许底层细胞质绿点，晶莹却不糊边
            if (bRow[px & 3] > 0.76 && edgeD < 0.78) continue;
            ctx.fillStyle = lit > 0.68 ? '#ecfeff' : (lit > 0.40 ? '#cffafe' : '#a5f3fc');
            ctx.fillRect(px, py, 1, 1);
          }
        }
        // 液泡高光弧
        pxDot(ctx, cx - rx * 0.55, cy - ry * 0.48, '#ffffff', 6, 1);
        pxDot(ctx, cx - rx * 0.65, cy - ry * 0.36, '#ffffff', 2, 2);
      }

      // 一小段 RNA 链（青/黄碱基 + 深色描边）
      function drawRnaStrand(ctx, x0, y0, t, i, amp) {
        const ox = x0 + Math.sin(t * 0.35 + i * 1.7) * 6;
        const oy = y0 + Math.cos(t * 0.3 + i) * 4;
        const ang = cellHash(i, 21) * Math.PI;
        const ca = Math.cos(ang), sa = Math.sin(ang);
        const pts = [];
        for (let k = -6; k <= 6; k++) {
          const w = Math.sin(t * 3 + k * 0.7 + i) * amp;
          pts.push([ox + ca * k * 1.2 - sa * w, oy + sa * k * 1.2 + ca * w]);
        }
        for (let k = 0; k < pts.length; k++) pxDot(ctx, pts[k][0] - 1, pts[k][1] - 1, '#0c2832', 3, 3);
        for (let k = 0; k < pts.length; k++) pxDot(ctx, pts[k][0], pts[k][1], k % 2 ? '#67e8f9' : '#fde047', 1, 1);
        return { x: ox, y: oy };
      }

      function renderCellFrame(t, dt) {
        const f = getCellFeatures();
        const s = f.s;
        const isPlant = f.kingdom === 'plant' && f.hasMembrane;
        const isFungi = f.kingdom === 'fungi' && f.hasMembrane;
        const hits = [];
        const reps = {};
        const addHit = (id, x, y, r) => {
          hits.push({ id, x, y, r });
          if (!reps[id]) reps[id] = { x, y: y - r - 2 };
        };
        cCtx.globalCompositeOperation = 'source-over';
        cCtx.globalAlpha = 1;
        cCtx.imageSmoothingEnabled = false;
        const mem = paintCellBackdrop(t, f);
        const caps = getCaps();
        const rnaFill = clamp01((state.resources.rna || 0) / Math.max(1, caps.rna));

        // —— 细胞外漂浮的小颗粒 ——
        for (let i = 0; i < 26; i++) {
          const px = (cellHash(i, 3) * WORLD_W + t * (3 + cellHash(i, 4) * 5)) % WORLD_W;
          const py = cellHash(i, 5) * WORLD_H + Math.sin(t * 0.7 + i) * 3;
          const nx = (px - CELL_CX) / CELL_RX, ny = (py - CELL_CY) / CELL_RY;
          if (f.hasMembrane && nx * nx + ny * ny < 1.15) continue;
          const dotCol = isPlant
            ? (i % 3 === 0 ? '#bbf7d0' : 'rgba(187, 247, 208, 0.42)')
            : (isFungi ? (i % 3 === 0 ? '#fde68a' : 'rgba(253, 230, 138, 0.40)') : (i % 4 === 0 ? '#99f6e4' : 'rgba(204, 251, 241, 0.45)'));
          pxDot(cCtx, px, py, dotCol, 1, 1);
        }

        // —— 还没有细胞膜：原始汤里漂着 RNA 片段 ——
        if (!f.hasMembrane) {
          const nStr = 5 + Math.round(rnaFill * 14);
          for (let i = 0; i < nStr; i++) {
            const p = drawRnaStrand(cCtx, 46 + cellHash(i, 11) * 324, 44 + cellHash(i, 12) * 146, t, i, 1.4);
            addHit('rna_strand', p.x, p.y, 7);
          }
          for (let k = 0; k < 72; k += 2) {
            const a = (k / 72) * Math.PI * 2 + t * 0.05;
            pxDot(cCtx, CELL_CX + Math.cos(a) * CELL_RX * 0.72, CELL_CY + Math.sin(a) * CELL_RY * 0.72, 'rgba(204, 251, 241, 0.5)', 2, 1);
          }
          finishCellFrame(t, dt, hits, reps);
          return;
        }

        // —— 植物细胞壁的胞间连丝（Plasmodesmata） ——
        if (isPlant) {
          for (let i = 0; i < 10; i++) {
            const a = (i / 10) * Math.PI * 2 + 0.25;
            const pOut = cellEdgePoint(a, t, 1, 'plant');
            const pIn = cellEdgePoint(a, t, mem.wallBand - 1, 'plant');
            for (let step = 0; step <= 6; step++) {
              const u = step / 6;
              const px = pOut.x + (pIn.x - pOut.x) * u;
              const py = pOut.y + (pIn.y - pOut.y) * u;
              pxDot(cCtx, px - 1, py - 1, '#092214', 3, 3);
              pxDot(cCtx, px, py, step % 2 === 0 ? '#fef08a' : '#86efac', 1, 1);
            }
          }
          const wp = cellEdgePoint(-Math.PI * 0.78, t, 2, 'plant');
          reps.cell_wall = { x: wp.x, y: wp.y - 4 };
        } else if (isFungi) {
          const wp = cellEdgePoint(-Math.PI * 0.78, t, 2, 'fungi');
          reps.chitin_wall = { x: wp.x, y: wp.y - 4 };
        }

        // —— 细胞外：相邻细胞的连接点 ——
        for (let k = 0; k < mem.nbCount; k++) {
          const nb = CELL_NEIGHBORS[k];
          const a = Math.atan2((nb.y - CELL_CY) / CELL_RY, (nb.x - CELL_CX) / CELL_RX);
          for (let j = -1; j <= 1; j++) {
            const p = cellEdgePoint(a + j * 0.06, t, -1, f.kingdom);
            pxDot(cCtx, p.x - 1, p.y - 1, '#0c2832', 3, 3);
            pxDot(cCtx, p.x, p.y, '#fde047', 1, 1);
          }
          addHit('colony', Math.max(14, Math.min(WORLD_W - 14, nb.x)), Math.max(14, Math.min(WORLD_H - 14, nb.y)), 16);
        }

        // —— 神经 / 电信号 / 菌网纤维（顶部穿过，电脉冲来回跑） ——
        const neuralSignalLv = (s.neural || 0) + (s.ani_ganglion || 0) + (s.land_cortex || 0)
          + (s.sea_sonar || 0) + (s.plt_network || 0) + (s.fng_woodwide || 0);
        if (neuralSignalLv > 0) {
          const yAt = (x) => 12 + Math.sin(x * 0.025 + 0.6) * 6;
          for (let x = 0; x < WORLD_W; x++) {
            const y = yAt(x);
            pxDot(cCtx, x, y - 2, '#0c2832', 1, 5);
            pxDot(cCtx, x, y - 1, (Math.floor(x / 14) % 2) ? '#fef3c7' : '#fde68a', 1, 3);
          }
          const tip = cellEdgePoint(-Math.PI / 2 - 0.3, t, -1, f.kingdom);
          const bx = tip.x, by0 = yAt(tip.x);
          for (let y = Math.round(by0); y <= tip.y; y++) {
            pxDot(cCtx, bx - 1 + Math.sin(y * 0.4) * 1, y, '#0c2832', 3, 1);
            pxDot(cCtx, bx + Math.sin(y * 0.4) * 1, y, '#fde68a', 1, 1);
          }
          const nPulse = Math.min(8, neuralSignalLv);
          for (let i = 0; i < nPulse; i++) {
            const px = (t * 70 + i * (WORLD_W / nPulse)) % WORLD_W;
            pxDot(cCtx, px - 1, yAt(px) - 2, '#5eead4', 4, 3);
            pxDot(cCtx, px, yAt(px) - 1, '#ffffff', 2, 1);
          }
          addHit('neural', 70, yAt(70), 9);
          addHit('neural', bx, (by0 + tip.y) / 2, 7);
        }

        // —— 鞭毛（左侧）与纤毛（仅单细胞与动物保留；植物/真菌多细胞不画鞭毛） ——
        const showFlagella = !f.isMulti || (!isPlant && !isFungi);
        const nFlag = showFlagella ? Math.min(6, (s.flagellum || 0) || (state.techs.motility ? 1 : 0)) : 0;
        for (let fi = 0; fi < nFlag; fi++) {
          const baseAng = Math.PI + (fi - (nFlag - 1) / 2) * 0.16;
          const bp = cellEdgePoint(baseAng, t, 0, f.kingdom);
          const dirx = Math.cos(baseAng), diry = Math.sin(baseAng);
          const pts = [];
          for (let seg = 0; seg < 30; seg++) {
            const along = seg * 2.2;
            const wav = Math.sin(t * 8 - seg * 0.45 + fi * 1.3) * (1 + seg * 0.22);
            pts.push([bp.x + dirx * along - diry * wav, bp.y + diry * along + dirx * wav]);
          }
          for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0] - 1, pts[k][1] - 1, '#0c2832', 3, 3);
          for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0], pts[k][1], k % 2 ? '#14b8a6' : '#99f6e4', 1, 1);
          drawCelPixelSphere(cCtx, bp.x + 3, bp.y, 3, '#fde68a', '#f59e0b', '#b45309', '#451a03');
          addHit('flagellum', pts[10][0], pts[10][1], 9);
        }
        if (showFlagella && (s.flagellum || 0) >= 3) {
          for (let ci = 0; ci < 56; ci++) {
            const a = (ci / 56) * Math.PI * 2;
            if (Math.cos(a) < -0.9) continue;
            const p0 = cellEdgePoint(a, t, -1, f.kingdom);
            const sw = Math.sin(t * 9 + ci * 0.8) * 0.35;
            for (let k = 1; k <= 4; k++) {
              pxDot(cCtx, p0.x + Math.cos(a + sw) * k, p0.y + Math.sin(a + sw) * k, k > 2 ? '#ccfbf1' : '#5eead4', 1, 1);
            }
          }
        }

        // —— 硅质硬壳的晶刺（单细胞 / 动物硅质印记保留） ——
        if (hasMut('silicate_wall') && !isPlant && !isFungi) {
          for (let k = 0; k < 8; k++) {
            const a = (k / 8) * Math.PI * 2;
            const p0 = cellEdgePoint(a, t, 0, f.kingdom);
            const ca = Math.cos(a), sa = Math.sin(a);
            for (let sp = 1; sp <= 7; sp++) pxDot(cCtx, p0.x + ca * sp - 1, p0.y + sa * sp - 1, '#0c2832', 3, 3);
            for (let sp = 1; sp <= 7; sp++) pxDot(cCtx, p0.x + ca * sp, p0.y + sa * sp, sp > 4 ? '#ffffff' : '#a5f3fc', 1, 1);
          }
        }

        // —— 海底化能：从左边热泉方向流进来的能量 ——
        if (hasMut('chemosynthesis') && !f.isMulti) {
          for (let k = 0; k < 10; k++) {
            const prog = (t * 0.5 + k / 10) % 1;
            const ex = prog * 46;
            const ey = CELL_CY + 38 + Math.sin(prog * 9 + t * 4) * 4;
            pxDot(cCtx, ex, ey, k % 2 === 0 ? '#fde047' : '#5eead4', 2, 1);
          }
        }

        // —— 仅在细胞时代遭遇噬菌体（predator.id === 'phage'）时才画趴在细胞膜外的病毒！ ——
        cellView.phagePos = null;
        if (predator.active && predator.id === 'phage') {
          const hp = getHeroWorldPos();
          const a = Math.atan2((predator.y - hp.y) / CELL_RY, (predator.x - hp.x) / CELL_RX);
          const p = cellEdgePoint(a, t, -14, f.kingdom);
          const bob = Math.sin(t * 5) * 1.5;
          const sc = 1 + predator.hitFlash * 0.15;
          drawCrispSpritePx(cCtx, IMG_POOL.phage, p.x, p.y + bob, 24 * sc, 28 * sc, false, 1);
          cellView.phagePos = { x: p.x, y: p.y };
          addHit('phage', p.x, p.y, 14);
        }

        // —— 细胞内部 ——
        const nucR = f.isEuk ? 19 + Math.min(11, Math.floor((s.nucleus || 1) * 1.5)) : 0;
        const NX = isPlant ? (CELL_CX + 58) : (CELL_CX + 10);
        const NY = isPlant ? (CELL_CY - 8) : (CELL_CY + 2);
        const vacAvoid = isPlant ? { x: CELL_CX - 38, y: CELL_CY + 6, rx: 48, ry: 32 } : null;
        const avoid = f.isEuk ? { x: NX, y: NY, r: nucR + 18 } : (f.isProk ? { x: CELL_CX, y: CELL_CY, r: 30 } : null);

        // —— 植物专属：中央大液泡 ——
        if (isPlant) {
          drawPlantCentralVacuole(cCtx, vacAvoid.x, vacAvoid.y, 44, 29, t);
          addHit('central_vacuole', vacAvoid.x, vacAvoid.y, 26);
        }

        const riboTotal = Math.min(140, (s.ribosome || 0) * 4 + (state.techs.rna_translation ? 4 : 0));
        let riboOnEr = 0;

        if (f.isEuk) {
          // 内质网：包在细胞核外的一层层膜，上面挂核糖体
          const nArcs = Math.min(3, 1 + Math.floor((s.ribosome || 0) / 4));
          const erSlots = [];
          for (let j = 0; j < nArcs; j++) {
            const rr = nucR + 7 + j * 6;
            const a0 = Math.PI * 0.35, a1 = Math.PI * 1.45;
            const pts = [];
            for (let th = a0; th <= a1; th += 1 / rr) {
              pts.push([NX + Math.cos(th) * rr * 1.15, NY + Math.sin(th) * rr * 0.92 + Math.sin(th * 6 + t * 0.8 + j) * 1.3]);
            }
            for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0] - 1, pts[k][1] - 1, '#312e81', 3, 3);
            for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0], pts[k][1], '#a5b4fc', 1, 1);
            for (let k = 2; k < pts.length; k += 5) erSlots.push(pts[k]);
            const mid = pts[Math.floor(pts.length / 2)];
            if (mid) addHit('er', mid[0], mid[1], 6);
          }
          riboOnEr = Math.min(erSlots.length, Math.floor(riboTotal * 0.5));
          for (let k = 0; k < riboOnEr; k++) {
            const p = erSlots[k];
            pxDot(cCtx, p[0] - 1, p[1] - 2, '#7c2d12', 2, 2);
            pxDot(cCtx, p[0] - 1, p[1] - 2, '#fb923c', 1, 1);
            addHit('ribosome', p[0], p[1] - 2, 2.5);
          }

          // 细胞核：双层核膜 + 核孔 + 染色质 + 核仁
          drawPixelRing(cCtx, NX, NY, nucR + 2, '#2e1065');
          drawCelPixelSphere(cCtx, NX, NY, nucR, '#ddd6fe', '#8b5cf6', '#5b21b6', '#2e1065');
          const nChrom = 3 + Math.min(6, s.nucleus || 1);
          for (let c = 0; c < nChrom; c++) {
            const ca = cellHash(c, 41) * Math.PI * 2 + t * 0.15;
            const cr = nucR * (0.25 + cellHash(c, 42) * 0.4);
            const ccx = NX + Math.cos(ca) * cr, ccy = NY + Math.sin(ca) * cr;
            for (let k = -3; k <= 3; k++) {
              pxDot(cCtx, ccx + k, ccy + Math.sin(t * 1.5 + k + c) * 1.5, k % 2 ? '#f5d0fe' : '#e9d5ff', 1, 1);
            }
          }
          drawCelPixelSphere(cCtx, NX - nucR * 0.28, NY + nucR * 0.22, Math.max(3, nucR * 0.28), '#c4b5fd', '#6d28d9', '#3b0764', '#1e0538');
          const nPores = Math.min(28, 6 + (s.nucleus || 1) * 2);
          for (let k = 0; k < nPores; k++) {
            const a = (k / nPores) * Math.PI * 2 + 0.2;
            const px = NX + Math.cos(a) * (nucR + 1), py = NY + Math.sin(a) * (nucR + 1);
            pxDot(cCtx, px - 1, py - 1, '#fdf4ff', 2, 2);
          }
          pxDot(cCtx, NX - nucR * 0.45, NY - nucR * 0.55, '#ffffff', 3, 1);
          addHit('nucleus', NX, NY, nucR);
        } else if (f.isProk) {
          // 原核细胞：没有细胞核，只有一圈缠绕的 DNA 环（拟核）+ 小质粒
          const pts = [];
          for (let k = 0; k < 96; k++) {
            const th = (k / 96) * Math.PI * 2;
            const r = 20 + Math.sin(th * 5 + t * 0.8) * 5 + Math.sin(th * 3 - t * 0.5) * 3;
            pts.push([CELL_CX + Math.cos(th) * r * 1.3, CELL_CY + Math.sin(th) * r]);
          }
          for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0] - 1, pts[k][1] - 1, '#451a03', 3, 3);
          for (let k = 0; k < pts.length; k++) pxDot(cCtx, pts[k][0], pts[k][1], k % 2 ? '#fbbf24' : '#fef08a', 1, 1);
          addHit('nucleoid', CELL_CX, CELL_CY, 24);
          const nPl = Math.min(4, Math.floor((s.ribosome || 0) / 2));
          for (let k = 0; k < nPl; k++) {
            const p = cellSpot(k, 61, 0.45, 0.75, null);
            const px = p.x + Math.sin(t * 0.4 + k) * 3, py = p.y + Math.cos(t * 0.35 + k) * 2;
            drawPixelRing(cCtx, px, py, 4, '#451a03');
            drawPixelRing(cCtx, px, py, 3, '#fbbf24');
            addHit('plasmid', px, py, 5);
          }
        }

        // —— 植物专属：叶绿体群（带类囊体叠层条纹，柔和双频漂浮） ——
        if (isPlant) {
          const nChloro = Math.min(14, Math.max(5, 4 + Math.floor(((s.organelle || 0) + (s.plt_plastid || 0) * 2) * 0.6)));
          for (let i = 0; i < nChloro; i++) {
            const a = (i / nChloro) * Math.PI * 2 + 0.35 + Math.sin(t * 0.14 + i) * 0.04;
            const p = cellEdgePoint(a, t, mem.totalEdgeBand + 16 + (i % 2) * 7, 'plant');
            if (avoid && Math.hypot(p.x - avoid.x, p.y - avoid.y) < avoid.r - 4) continue;
            const cx = p.x + Math.sin(t * 0.32 + i * 1.3) * 1.6 + Math.cos(t * 0.58 + i) * 0.5;
            const cy = p.y + Math.cos(t * 0.28 + i) * 1.3;
            const ang = a + Math.PI * 0.5 + Math.sin(t * 0.24 + i) * 0.14;
            drawPixelChloroplast(cCtx, cx, cy, ang);
            addHit('chloroplast', cx, cy, 8);
          }
        }

        // 游离核糖体
        for (let k = riboOnEr; k < riboTotal; k++) {
          const p = cellSpot(k, 17, 0.14, 0.80, avoid, vacAvoid);
          const px = p.x + Math.sin(t * 0.52 + k * 1.3) * 1.4, py = p.y + Math.cos(t * 0.44 + k) * 1.4;
          pxDot(cCtx, px - 1, py - 1, '#7c2d12', 2, 2);
          pxDot(cCtx, px - 1, py - 1, '#fb923c', 1, 1);
          addHit('ribosome', px, py, 2.5);
        }

        // RNA 片段：RNA 存得越多，细胞里漂得越多
        const nRna = 2 + Math.round(rnaFill * (f.isEuk ? 5 : 9));
        for (let i = 0; i < nRna; i++) {
          const p = cellSpot(i, 29, 0.22, 0.72, avoid, vacAvoid);
          const q = drawRnaStrand(cCtx, p.x, p.y, t, i + 3, 1.1);
          addHit('rna_strand', q.x, q.y, 6);
        }

        // 线粒体 + 周围冒出的 ATP 火花
        const nMito = Math.min(isPlant ? 8 : 16, (s.mitochondria || 0) || (state.techs.aerobic_respiration ? 1 : 0));
        const atpFill = state.unlockedRes.atp ? clamp01((state.resources.atp || 0) / Math.max(1, caps.atp)) : 0;
        for (let i = 0; i < nMito; i++) {
          const p = cellSpot(i, 53, 0.32, 0.74, avoid, vacAvoid);
          const mx = p.x + Math.sin(t * 0.28 + i) * 1.9 + Math.cos(t * 0.51 + i * 1.3) * 0.5;
          const my = p.y + Math.cos(t * 0.24 + i) * 1.5;
          const ang = cellHash(i, 54) * Math.PI + Math.sin(t * 0.26 + i) * 0.22;
          drawPixelCapsule(cCtx, mx, my, 18, 5, ang, '#fed7aa', '#fb923c', '#c2410c', '#431407', '#fef08a');
          const nSpark = Math.round(atpFill * 3);
          for (let k = 0; k < nSpark; k++) {
            const sa = t * 1.9 + k * 2.1 + i;
            if (Math.sin(t * 5.2 + k + i) > 0.1) pxDot(cCtx, mx + Math.cos(sa) * 11, my + Math.sin(sa) * 7, '#fde047', 2, 1);
          }
          addHit('mitochondria', mx, my, 8);
        }

        // 细胞器（吸收养分的绿色小泡；植物细胞已画叶绿体，减少重复绿泡）
        const nOrg = Math.min(isPlant ? 8 : 22, s.organelle || 0);
        for (let i = 0; i < nOrg; i++) {
          const p = cellSpot(i, 37, 0.18, 0.78, avoid, vacAvoid);
          const ox = p.x + Math.sin(t * 0.44 + i * 1.7) * 2.2 + Math.cos(t * 0.75 + i) * 0.5;
          const oy = p.y + Math.cos(t * 0.38 + i) * 1.9;
          const r = i % 3 === 0 ? 5 : 4;
          drawCelPixelSphere(cCtx, ox, oy, r, '#ecfccb', '#86efac', '#16a34a', '#052e16');
          pxDot(cCtx, ox - 1, oy - 2, '#ffffff', 1, 1);
          addHit('organelle', ox, oy, r + 1);
        }

        // 异养吞食：食物泡里关着一个小细菌
        if (hasMut('heterotrophy') && !isPlant) {
          const fx = CELL_CX - 78, fy = CELL_CY + 34;
          drawCelPixelSphere(cCtx, fx, fy, 11, '#fef9c3', '#fde68a', '#eab308', '#713f12');
          drawPixelCapsule(cCtx, fx, fy, 11, 3, t * 0.35, '#bbf7d0', '#4ade80', '#166534', '#052e16', null);
          addHit('food_vacuole', fx, fy, 11);
        }
        // 海底化能：储能的硫粒
        if (hasMut('chemosynthesis') && !isPlant) {
          for (let k = 0; k < 6; k++) {
            const p = cellEdgePoint(Math.PI * 0.75 + k * 0.12, t, mem.totalEdgeBand + 6, f.kingdom);
            drawCelPixelSphere(cCtx, p.x, p.y, 2, '#fef9c3', '#facc15', '#a16207', '#422006');
            if (k === 0) addHit('chemo', p.x, p.y, 5);
          }
        }

        // —— 真菌专属：分解酶分泌囊泡（沿几丁质细胞壁内侧运出酶液） ——
        if (isFungi) {
          const nEnz = Math.min(12, 6 + (s.fng_enzyme || 0) + (s.fng_digester || 0));
          for (let i = 0; i < nEnz; i++) {
            const a = t * 0.16 + (i / nEnz) * Math.PI * 2 + 0.4;
            const pulse = ((t * 0.55 + i * 0.27) % 1);
            const pIn = cellEdgePoint(a, t, mem.totalEdgeBand + 12 - pulse * 5, 'fungi');
            drawCelPixelSphere(cCtx, pIn.x, pIn.y, 4, '#fef9c3', '#f59e0b', '#b45309', '#451a03');
            pxDot(cCtx, pIn.x - 1, pIn.y - 1, '#ffffff', 1, 1);
            // 穿壁而出的微量消化酶粒子
            const pOut = cellEdgePoint(a, t, -3 - pulse * 8, 'fungi');
            pxDot(cCtx, pOut.x, pOut.y, pulse < 0.5 ? '#fde047' : '#fbbf24', 2, 1);
            addHit('enzyme_vesicle', pIn.x, pIn.y, 6);
          }
        }

        // 溶酶体：沿着细胞膜内侧柔和巡逻
        const nLyso = Math.min(14, s.lysosome || 0);
        for (let i = 0; i < nLyso; i++) {
          const a = t * 0.19 + (i / Math.max(1, nLyso)) * Math.PI * 2;
          const p = cellEdgePoint(a, t, mem.totalEdgeBand + 9 + Math.sin(t * 0.9 + i) * 1.8, f.kingdom);
          drawCelPixelSphere(cCtx, p.x, p.y, 4, '#ffe4e6', '#fb7185', '#be123c', '#4c0519');
          if (Math.sin(t * 4.5 + i) > 0.3) pxDot(cCtx, p.x + 1, p.y - 1, '#fff1f2', 1, 1);
          addHit('lysosome', p.x, p.y, 5);
        }

        // 细胞膜上的通道蛋白 + 沿膜柔和流转的脂质微光（membrane shimmer）
        const nCh = Math.min(36, 4 + (s.membrane || 0) * 2);
        for (let i = 0; i < nCh; i++) {
          const a = (i / nCh) * Math.PI * 2 + 0.13;
          const p = cellEdgePoint(a, t, mem.wallBand + mem.memBand * 0.5 + 0.5, f.kingdom);
          pxDot(cCtx, p.x - 2, p.y - 2, '#0c2832', 4, 4);
          pxDot(cCtx, p.x - 1, p.y - 1, i % 3 === 0 ? '#f59e0b' : '#fb7185', 2, 2);
        }
        const shimmerCol = isPlant ? '#dcfce7' : (isFungi ? '#fef3c7' : '#e0f2fe');
        for (let sh = 0; sh < 5; sh++) {
          const sa = t * 0.34 + (sh / 5) * Math.PI * 2;
          if (Math.sin(t * 2.2 + sh * 1.7) > -0.25) {
            const sp = cellEdgePoint(sa, t, mem.wallBand + 1.5, f.kingdom);
            pxDot(cCtx, sp.x, sp.y, '#ffffff', 2, 1);
            const sp2 = cellEdgePoint(sa - 0.04, t, mem.wallBand + 1.5, f.kingdom);
            pxDot(cCtx, sp2.x, sp2.y, shimmerCol, 1, 1);
          }
        }
        reps.membrane = cellEdgePoint(-Math.PI * 0.56, t, mem.wallBand - 2, f.kingdom);

        finishCellFrame(t, dt, hits, reps);
      }

      function finishCellFrame(t, dt, hits, reps) {
        // 指向的细胞器高亮
        const hid = cellView.hoverId;
        if (hid && hid !== 'cytoplasm' && hid !== 'water' && hid !== 'membrane' && hid !== 'cell_wall' && hid !== 'chitin_wall') {
          let n = 0;
          for (let i = 0; i < hits.length && n < 30; i++) {
            const h = hits[i];
            if (h.id !== hid) continue;
            drawPixelRing(cCtx, h.x, h.y, Math.max(3, h.r + 2), Math.sin(t * 7) > 0 ? '#fef08a' : '#ffffff');
            n++;
          }
        }
        // 左上方的柔和暖光 + 冬季细胞微暖生物荧光呼吸
        const cellSW = getSeasonWeights();
        const warmPulse = 0.28 + 0.04 * Math.sin(t * 1.8) + cellSW.w[3] * 0.14;
        drawBayerPixelLight(cCtx, 112, 34, 72, 'rgba(255, 249, 219, 0.30)', warmPulse);
        if (cellSW.w[3] > 0.05) {
          drawBayerPixelLight(cCtx, CELL_CX, CELL_CY, 64, 'rgba(254, 240, 138, 0.22)', 0.24 * cellSW.w[3]);
        }

        // 点击爆点 + 清晰像素拖尾
        const bs = cellView.bursts;
        for (let i = bs.length - 1; i >= 0; i--) {
          const p = bs[i];
          p.prevX = p.x;
          p.prevY = p.y;
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          p.vx *= Math.max(0.84, 1 - dt * 1.4);
          p.vy += 52 * dt;
          p.life -= dt;
          if (p.life <= 0) { bs.splice(i, 1); continue; }
          if (p.life > 0.12 && p.prevX != null) {
            pxDot(cCtx, (p.x + p.prevX) * 0.5, (p.y + p.prevY) * 0.5, p.trailCol || '#fef9c3', 1, 1);
          }
          pxDot(cCtx, p.x, p.y, p.col, p.sz, p.sz);
        }
        cellView.hits = hits;
        cellView.reps = reps;
      }

      function hitTestCell(wx, wy) {
        const hits = cellView.hits;
        let best = null, bestScore = Infinity;
        for (let i = 0; i < hits.length; i++) {
          const h = hits[i];
          const d = Math.hypot(wx - h.x, wy - h.y);
          if (d <= Math.max(4, h.r + 1.5)) {
            const score = (h.id === 'phage' ? -1000 : 0) + (h.id === 'central_vacuole' ? 120 : 0) + h.r * 2 + d;
            if (score < bestScore) { bestScore = score; best = h.id; }
          }
        }
        if (best) return best;
        const f = getCellFeatures();
        if (!f.hasMembrane) return 'water';
        const nx = (wx - CELL_CX) / CELL_RX, ny = (wy - CELL_CY) / CELL_RY;
        const d = Math.sqrt(nx * nx + ny * ny);
        const edge = cellShapeEdge(Math.atan2(ny, nx), performance.now() * 0.001, f.kingdom);
        const inv = d > 0.0001 ? 1 / d : 0;
        const localR = d > 0.0001 ? Math.hypot(nx * inv * CELL_RX, ny * inv * CELL_RY) : CELL_RY;
        const k = (edge - d) * localR;
        if (f.kingdom === 'plant' && k >= -2 && k <= 9) return 'cell_wall';
        if (f.kingdom === 'fungi' && k >= -2 && k <= 8) return 'chitin_wall';
        if (Math.abs(k) < 5) return 'membrane';
        return d < edge ? 'cytoplasm' : 'water';
      }

      function inspectCellPart(id, clientX, clientY, isRefresh = false) {
        if (STRUCT_BY_ID[id] && STRUCT_BY_ID[id].eraTier === 1) {
          inspectStructure(id, { forceCell: true }, clientX, clientY, isRefresh);
          return;
        }
        const f = getCellFeatures();
        const info = {
          colony:          ['相邻细胞', '多细胞组织', '与当前细胞紧挨着的伙伴细胞，通过连接点互通养分与信号。', '多细胞生物的组织基础'],
          neural:          ['信号传导纤维', '感知网络', '细胞外传过的高速电信号或化学脉冲，协调全身动作与发育。', '由神经节 / 大脑 / 电信号网 / 地下菌网提供'],
          cell_wall:       ['纤维素细胞壁', '植物细胞', '由坚韧纤维素搭成的多边形外墙，既撑起挺拔体形，又留有胞间连丝与相邻细胞互通养分。', '植物界专属结构'],
          chloroplast:     ['叶绿体', '光合工厂', '绿色的椭圆形细胞器，里面叠着类囊体片层，能把阳光和水直接变成能量。', '植物界专属 · 随光合构造增多'],
          central_vacuole: ['中央液泡', '储水库', '占满植物细胞大片空间的晶莹水囊，储存水分、矿物质与防虫苦碱，撑起挺拔枝叶。', '植物界专属结构'],
          chitin_wall:     ['几丁质细胞壁', '真菌细胞', '厚实耐酸的几丁质外壳，保护菌丝钻进土壤和腐木时不被撑破。', '真菌界专属结构'],
          enzyme_vesicle:  ['分解酶囊泡', '分泌工具', '装满胞外消化酶的金色小泡，送到细胞壁外释放，把枯木和残骸化作养料。', '真菌界专属 · 随分解构造增多'],
          nucleoid:        ['拟核 DNA 环', '原核细胞', '原核细胞还没有细胞核，基因是一圈裸露的 DNA 环，直接泡在细胞质里。', '长出细胞核后，DNA 会被包进核里'],
          plasmid:         ['质粒', '小 DNA 环', '额外的小基因环，能在细胞之间互相交换。', '数量随核糖体增加'],
          er:              ['内质网', '真核细胞', '包在细胞核外的一层层膜，上面挂满核糖体，是加工蛋白质的流水线。', '核糖体越多，内质网层数越多'],
          rna_strand:      ['RNA 片段', '资源', '漂在细胞里的遗传小片段。RNA 存得越多，这里漂得越多。', `当前 RNA：${fmt(state.resources.rna || 0)}`],
          food_vacuole:    ['食物泡', '异养吞食', '把吞进来的小细菌包起来，慢慢消化成养分。', '来自印记「异养吞食」'],
          chemo:           ['硫粒', '化能合成', '储存从热泉化学物质里拿到的能量。', '来自印记「化能合成」'],
          phage:           ['来袭病毒', '敌人', '病毒正趴在细胞膜外，想把自己的基因注射进来！', `点它消灭（剩 ${predator.hp}/${predator.maxHp} 下）`],
          cytoplasm:       ['细胞质', '细胞内部', '细胞里像果冻一样的液体，所有细胞器都泡在里面。', '左键点击：采集 RNA'],
          water:           [f.kingdom === 'plant' ? '细胞间隙' : (f.kingdom === 'fungi' ? '菌丝外基质' : '细胞外液'), '环境', '包围在细胞外侧的液态与营养环境，溶着各种小分子原料。', '左键点击：采集 RNA']
        }[id];
        if (info) {
          setInspector(info[0], info[1], info[2], info[3]);
          if (id === 'water' || id === 'cytoplasm') {
            if (!isRefresh) hideFloatingTip();
          } else {
            showFloatingTip({ title: info[0], tag: info[1], desc: info[2], effect: info[3] }, clientX, clientY, isRefresh);
          }
        }
      }

      const cellBadgeEls = {};
      const CELL_BADGE_NAMES = {
        nucleus: '细胞核', ribosome: '核糖体', mitochondria: '线粒体', organelle: '细胞器',
        lysosome: '溶酶体', flagellum: '鞭毛', colony: '相邻细胞', neural: '信号纤维',
        membrane: '细胞膜', nucleoid: '拟核 DNA', er: '内质网', food_vacuole: '食物泡', rna_strand: 'RNA',
        cell_wall: '纤维素细胞壁', chloroplast: '叶绿体', central_vacuole: '中央液泡',
        chitin_wall: '几丁质细胞壁', enzyme_vesicle: '分解酶囊泡', phage: '来袭病毒'
      };
      function updateCellBadges(vt, show) {
        const layer = document.getElementById('cellBadgeLayer');
        if (!layer) return;
        const used = {};
        if (show && badgesVisible && vt) {
          const s = state.structures;
          Object.keys(cellView.reps).forEach((id) => {
            const name = CELL_BADGE_NAMES[id];
            if (!name) return;
            const rp = cellView.reps[id];
            const p = worldToScreenPct(rp.x, rp.y, vt);
            if (p.pctX < 3 || p.pctX > 97 || p.pctY < 7 || p.pctY > 97) return;
            let el = cellBadgeEls[id];
            if (!el) {
              el = document.createElement('div');
              el.className = 'cell-badge';
              layer.appendChild(el);
              cellBadgeEls[id] = el;
            }
            const c = (STRUCT_BY_ID[id] && STRUCT_BY_ID[id].eraTier === 1) ? s[id] : 0;
            const txt = (typeof c === 'number' && c > 0) ? `${name} ×${c}` : name;
            if (el.textContent !== txt) el.textContent = txt;
            el.style.left = p.pctX.toFixed(1) + '%';
            el.style.top = p.pctY.toFixed(1) + '%';
            el.style.display = '';
            used[id] = true;
          });
        }
        Object.keys(cellBadgeEls).forEach((id) => {
          if (!used[id]) cellBadgeEls[id].style.display = 'none';
        });
      }

      function hideWorldBadges() {
        ['badgeVent', 'badgeMineral', 'badgeReef', 'badgeShore', 'badgePhage'].forEach((id) => {
          const el = document.getElementById(id);
          if (el) el.classList.add('hidden');
        });
      }

      function syncCellViewOverlay() {
        const inCell = cellView.mode === 'cell';
        const bar = document.getElementById('cellViewBar');
        const hint = document.getElementById('cellViewHint');
        if (bar) { bar.classList.toggle('hidden', !inCell); bar.classList.toggle('flex', inCell); }
        if (hint) hint.classList.toggle('hidden', !inCell);
        const title = document.getElementById('cellViewTitle');
        if (title && inCell) title.textContent = getCellViewTitle();
        const exitBtn = document.getElementById('btnExitCellView');
        if (exitBtn) {
          const land = isLandSeason(getEvoStage(), getSceneInfo());
          exitBtn.textContent = land ? '返回陆地' : '返回海洋';
        }
        const focusBar = document.getElementById('camFocusBar');
        if (focusBar) focusBar.style.opacity = cellView.mode === 'world' ? '' : '0.45';
        if (!inCell) updateCellBadges(null, false);
      }

      function enterCellView() {
        if (cellView.mode !== 'world') return;
        cellView.savedCam = { u: panU, v: panV, zoom: camZoom };
        camGlideTarget = null;
        cellView.mode = 'enter';
        cellView.prog = 0;
        cellView.hoverId = null;
        hoveredLandmarkAction = null;
        hoveredTarget = null;
        lastDefaultTipKey = '';
        hideFloatingTip(true);
        AudioFX.tap(360, 0.12, 'sine', 0.035);
        setTimeout(() => AudioFX.tap(540, 0.14, 'sine', 0.03), 380);
        syncCellViewOverlay();
      }

      function exitCellView() {
        if (cellView.mode !== 'cell') return;
        cellView.mode = 'exit';
        cellView.prog = 0;
        cellView.hoverId = null;
        hoveredTarget = null;
        lastDefaultTipKey = '';
        hideFloatingTip(true);
        cellView.bursts.length = 0;
        AudioFX.tap(520, 0.12, 'sine', 0.03);
        setTimeout(() => AudioFX.tap(340, 0.14, 'sine', 0.03), 300);
        syncCellViewOverlay();
      }

      function cellTransitionEase() {
        return cellView.mode === 'enter' ? cellView.prog : 1 - cellView.prog;
      }

      // 过渡镜头：先平移到主角，再加速推近
      function applyCellTransitionCamera() {
        const sc = cellView.savedCam || { u: WORLD_W / 2, v: WORLD_H / 2, zoom: 1 };
        const e = cellTransitionEase();
        const hp = getHeroWorldPos();
        const zk = easeInCubic(clamp01(e / 0.78));
        const pk = easeInOutQuad(clamp01(e / 0.55));
        camZoom = sc.zoom + (CELL_DIVE_ZOOM - sc.zoom) * zk;
        panU = sc.u + (hp.x - sc.u) * pk;
        panV = sc.v + (hp.y - sc.v) * pk;
      }

      function finishCellTransition() {
        burstParticles.length = 0;
        if (cellView.mode === 'enter') {
          cellView.mode = 'cell';
          panU = WORLD_W / 2; panV = WORLD_H / 2; camZoom = 1;
        } else if (cellView.mode === 'exit') {
          cellView.mode = 'world';
          const sc = cellView.savedCam || { u: WORLD_W / 2, v: WORLD_H / 2, zoom: 1 };
          panU = sc.u; panV = sc.v; camZoom = sc.zoom;
        }
        cellView.prog = 0;
        syncCellViewOverlay();
      }

      // Bayer 棋盘格溶解：从中心向外逐格显现细胞内部
      function applyCellDissolve(m) {
        if (m >= 1) return;
        if (!cellMaskImage) {
          cellMaskImage = cellMaskCtx.createImageData(WORLD_W, WORLD_H);
          cellMaskBuf = new Uint32Array(cellMaskImage.data.buffer);
        }
        const buf = cellMaskBuf;
        for (let y = 0; y < WORLD_H; y++) {
          const bRow = BAYER4[y & 3];
          const ny = (y - CELL_CY) / CELL_RY;
          const rowBase = y * WORLD_W;
          for (let x = 0; x < WORLD_W; x++) {
            const nx = (x - CELL_CX) / CELL_RX;
            const dist = Math.min(1, Math.sqrt(nx * nx + ny * ny) / 1.3);
            buf[rowBase + x] = (dist * 0.6 + bRow[x & 3] * 0.4 < m) ? 0xffffffff : 0;
          }
        }
        cellMaskCtx.putImageData(cellMaskImage, 0, 0);
        cCtx.globalCompositeOperation = 'destination-in';
        cCtx.drawImage(cellMaskCanvas, 0, 0);
        cCtx.globalCompositeOperation = 'source-over';
      }

      function blitCellTransition(vt, t, dt) {
        const e = cellTransitionEase();
        const m = clamp01((e - 0.42) / 0.45);
        if (m <= 0) return;
        renderCellFrame(t, dt);
        applyCellDissolve(m);
        const sc = 0.58 + 0.42 * easeOutCubic(clamp01((e - 0.42) / 0.58));
        const base = Math.min(vt.cw / WORLD_W, vt.ch / WORLD_H) * sc;
        const w = Math.round(WORLD_W * base), h = Math.round(WORLD_H * base);
        ctx2d.imageSmoothingEnabled = false;
        ctx2d.drawImage(cellCanvas, Math.round((vt.cw - w) / 2), Math.round((vt.ch - h) / 2), w, h);
      }

      function renderCellView(t, dt) {
        renderCellFrame(t, dt);
        const vt = getViewTransform();
        ctx2d.imageSmoothingEnabled = false;
        ctx2d.fillStyle = '#0e3540';
        ctx2d.fillRect(0, 0, vt.cw, vt.ch);
        ctx2d.drawImage(
          cellCanvas,
          0, 0, WORLD_W, WORLD_H,
          vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale)
        );
        updateCellBadges(vt, true);
        const title = document.getElementById('cellViewTitle');
        const tt = getCellViewTitle();
        if (title && title.textContent !== tt) title.textContent = tt;
      }

      function handleCellViewClick(e) {
        const { wx, wy } = screenClientToWorld(e.clientX, e.clientY);
        const hit = hitTestCell(wx, wy);
        if (hit === 'phage') { hitPredator(e.clientX, e.clientY, false); return; }
        clickRna(e.clientX, e.clientY, wx, wy);
        if (hit) {
          hoveredTarget = { kind: 'cellpart', id: hit };
          inspectCellPart(hit, e.clientX, e.clientY);
        }
      }

      function spawnPixelBurst(wx, wy, colorHex, count = 10) {
        let target = burstParticles;
        if (cellView.mode === 'cell') {
          target = cellView.bursts;
          // 病毒的世界坐标 → 细胞视图里它趴着的位置
          if (predator && wx === predator.x && wy === predator.y && cellView.phagePos) {
            wx = cellView.phagePos.x;
            wy = cellView.phagePos.y;
          }
        }
        const total = Math.max(4, count);
        for (let i = 0; i < total; i++) {
          const ang = (Math.PI * 2 * i) / total + (Math.random() - 0.5) * 0.45;
          const spd = 18 + Math.random() * 34;
          target.push({
            x: wx, y: wy,
            prevX: wx, prevY: wy,
            vx: Math.cos(ang) * spd,
            vy: Math.sin(ang) * spd - 11,
            sz: i % 3 === 0 ? 2 : 1,
            col: i % 4 === 0 ? '#ffffff' : colorHex,
            trailCol: colorHex,
            life: 0.52 + Math.random() * 0.14
          });
        }
      }

      // ---- Snowball crisis FX: brinicles, cold water, light edge frost ----
      // Camera is underwater, so no sea surface / floating ice. Instead:
      //  * Brinicles (盐水冰柱): cold brine sinks from the sea ice above the frame,
      //    freezing a hollow ice tube that grows down and spreads ice on the seafloor.
      //  * Cold water: mild desaturate + blue grade, ambient motion slowed.
      //  * Edge frost: crystals creep a little way in from the corners (kept light).
      const snowFx = { t: 0, coldK: 0, frostP: 0, clock: null, lastNow: null, frostStages: null };
      window.__snowFx = snowFx; // debug hook (like __epochLoadStage)
      function fxHash(a, b) {
        let h = (a * 374761393 + b * 668265263) | 0;
        h = Math.imul(h ^ (h >>> 13), 1274126177);
        return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
      }

      function drawBrinicle(ctx, b, t) {
        const L = b.floorY;
        const growDur = 28 + L * 0.18;
        const g = Math.max(0, Math.min(1, (snowFx.t - b.delay) / growDur));
        if (g <= 0) return;
        const grow = 1 - (1 - g) * (1 - g);
        const cur = Math.max(2, Math.round(L * grow));
        const colX = (y) => b.x + Math.round(Math.sin(y * 0.09 + b.seed) * 1.2);

        // Seafloor ice spreading once the tube touches down
        if (g >= 1) {
          const s = Math.min(1, (snowFx.t - b.delay - growDur) / 40);
          const rx = Math.round(3 + (b.w * 2.6) * s), ry = Math.max(1, Math.round(rx * 0.4));
          const fx = colX(L), fy = L;
          for (let dy = -ry; dy <= ry; dy++) {
            const py = fy + dy;
            if (py < 0 || py >= WORLD_H) continue;
            for (let dx = -rx; dx <= rx; dx++) {
              const d = Math.hypot(dx / rx, dy / ry);
              if (d > 1) continue;
              const px = fx + dx;
              if (px < 0 || px >= WORLD_W) continue;
              if (BAYER4[py & 3][px & 3] < (1 - d) * 0.85) pxDot(ctx, px, py, d < 0.45 ? '#ffffff' : '#e0f2fe', 1, 1);
            }
          }
          for (let k = 0; k < 6; k++) {
            const a = (k / 6) * Math.PI * 2 + b.seed;
            const len = rx * (0.9 + fxHash(k, b.seed) * 0.5);
            for (let r = 2; r < len; r++) {
              const px = Math.round(fx + Math.cos(a) * r), py = Math.round(fy + Math.sin(a) * r * 0.4);
              pxDot(ctx, px, py + 1, '#7dd3fc', 1, 1);
              pxDot(ctx, px, py, '#ffffff', 1, 1);
            }
          }
        }

        // The ice tube itself: flared where it hangs from the sea ice, knobbly, hollow brine core
        for (let y = 0; y <= cur; y++) {
          const u = y / L;
          let half = b.w * 0.5 * (1 - 0.45 * u) + Math.pow(1 - u, 5) * b.w * 0.9;
          if (g >= 1) half += Math.pow(Math.max(0, (y - L + 6) / 6), 2) * b.w * 0.5; // foot flare
          if (y > cur - 3 && g < 1) half *= 0.55 + (cur - y) * 0.15;                // rounded growing tip
          half += (fxHash(y >> 2, b.seed) - 0.5) * 1.1;
          half = Math.max(0, Math.round(half));
          const cx = colX(y);
          ctx.fillStyle = '#0c4a6e';
          ctx.fillRect(cx - half - 1, y, 1, 1);
          ctx.fillRect(cx + half + 1, y, 1, 1);
          ctx.fillStyle = '#bae6fd';
          ctx.fillRect(cx - half, y, half * 2 + 1, 1);
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(cx - half, y, half >= 3 ? 2 : 1, 1);
          if (half >= 1) { ctx.fillStyle = '#7dd3fc'; ctx.fillRect(cx + half, y, 1, 1); }
          if (half >= 2 && (y % 3) !== 0) { ctx.fillStyle = '#93c5fd'; ctx.fillRect(cx, y, 1, 1); }
        }
        const tipX = colX(cur);
        pxDot(ctx, tipX - 1, cur + 1, '#0c4a6e', 3, 1);

        if (g < 1) {
          // Sinking brine + cold shimmer at the growing tip
          for (let k = 0; k < 3; k++) {
            const p = ((t * 0.9 + k / 3 + b.seed * 0.13) % 1);
            pxDot(ctx, tipX + (k - 1), cur + 2 + Math.round(p * 12), p > 0.7 ? '#bae6fd' : '#e0f2fe', 1, 2);
          }
          drawBayerPixelLight(ctx, tipX, cur, 7, 'rgba(224, 247, 255, 0.55)', 0.5);
        }
      }

      function buildFrostStages() {
        const W = WORLD_W, H = WORLD_H;
        const birth = new Float32Array(W * H).fill(9);
        const col = new Uint8Array(W * H);
        let s = 98765;
        const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
        const cornerW = (a) => Math.pow(Math.max(0, 1 - a / 70), 2);
        const set = (x, y, b, c) => {
          if (x < 0 || y < 0 || x >= W || y >= H) return;
          const i = y * W + x;
          if (b < birth[i]) { birth[i] = b; col[i] = c; }
        };
        // Dithered rime band hugging the edges, thicker toward the corners
        for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
          const ex = Math.min(x, W - 1 - x), ey = Math.min(y, H - 1 - y);
          const e = Math.min(ex, ey);
          if (e > 12) continue;
          const along = ey <= ex ? ex : ey;
          const cw = cornerW(along);
          const depth = 0.6 + 9 * cw + fxHash(along >> 2, ey <= ex ? 1 : 2) * 1.4;
          if (e >= depth) continue;
          const r = e / depth;
          if (BAYER4[y & 3][x & 3] < r * 0.95 - 0.05) continue;
          set(x, y, 0.04 + r * 0.45 + (1 - cw) * 0.35, r < 0.35 ? 3 : 1);
        }
        // Branching ice crystals growing inward, mostly from the corners
        const corners = [[0, 0, 1, 1], [W - 1, 0, -1, 1], [0, H - 1, 1, -1], [W - 1, H - 1, -1, -1]];
        const grow = (x0, y0, ang, len, b0, depth) => {
          let x = x0, y = y0;
          for (let step = 0; step < len; step++) {
            x += Math.cos(ang); y += Math.sin(ang);
            const bx = Math.round(x), by = Math.round(y);
            const b = b0 + (step / Math.max(1, len)) * (1 - b0) * 0.9;
            set(bx + 1, by + 1, b, 2);
            set(bx, by, b, depth === 0 ? 3 : 1);
            if (depth < 2 && step > 1 && step % 3 === 0 && len - step > 2) {
              const side = (step / 3) % 2 ? 1 : -1;
              grow(x, y, ang + side * Math.PI / 3, (len - step) * 0.45, b, depth + 1);
            }
          }
        };
        for (let n = 0; n < 46; n++) {
          const [cx, cy, sx, sy] = corners[Math.floor(rnd() * 4)];
          const a = Math.pow(rnd(), 1.6) * 90;
          const cw = cornerW(a);
          const onTop = rnd() < 0.62;
          const x0 = onTop ? cx + sx * a : cx, y0 = onTop ? cy : cy + sy * a * 0.6;
          const base = onTop ? Math.atan2(sy, 0) : Math.atan2(0, sx);
          const ang = base + (rnd() - 0.5) * 1.1;
          const len = 2 + (8 + rnd() * 7) * cw;
          if (len < 3) continue;
          grow(x0, y0, ang, len, 0.1 + (1 - cw) * 0.4, 0);
        }
        const COLS = [null, [240, 249, 255], [125, 211, 252], [255, 255, 255]];
        const stages = [];
        for (let k = 0; k < 6; k++) {
          const p = (k + 1) / 6;
          const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
          const c = cv.getContext('2d');
          const img = c.createImageData(W, H);
          for (let i = 0; i < W * H; i++) {
            if (birth[i] > p || !col[i]) continue;
            const rgb = COLS[col[i]];
            img.data[i * 4] = rgb[0]; img.data[i * 4 + 1] = rgb[1]; img.data[i * 4 + 2] = rgb[2]; img.data[i * 4 + 3] = 255;
          }
          c.putImageData(img, 0, 0);
          stages.push(cv);
        }
        return stages;
      }

      let visualSeasonProg = null;
      function stepVisualSeasonProgress(dt) {
        const target = getSeasonProgress();
        if (visualSeasonProg == null || !isFinite(visualSeasonProg)) {
          visualSeasonProg = target;
          return visualSeasonProg;
        }
        // 在 [0, 4) 环上走最短弧平滑过渡，彻底告别季节硬切
        let diff = target - visualSeasonProg;
        while (diff > 2) diff -= 4;
        while (diff < -2) diff += 4;
        const k = Math.min(1, Math.max(0.02, (dt || 0.016) * 2.2));
        visualSeasonProg = ((visualSeasonProg + diff * k) % 4 + 4) % 4;
        return visualSeasonProg;
      }

      function renderPixelScene(nowMs, dt) {
        if (!ctx2d || !pxCanvas) return;
        syncOrganism3DVoxels();

        const cvMode = cellView.mode;
        if (cvMode === 'enter' || cvMode === 'exit') {
          cellView.prog = Math.min(1, cellView.prog + Math.min(0.1, dt || 0) / (cvMode === 'enter' ? CELL_ENTER_SEC : CELL_EXIT_SEC));
          camGlideTarget = null;
          applyCellTransitionCamera();
        }

        if (camGlideTarget) {
          const k = Math.min(1, dt * 8.5);
          panU += (camGlideTarget.u - panU) * k;
          panV += (camGlideTarget.v - panV) * k;
          camZoom += (camGlideTarget.zoom - camZoom) * k;
          if (
            Math.abs(camGlideTarget.u - panU) < 0.4 &&
            Math.abs(camGlideTarget.v - panV) < 0.4 &&
            Math.abs(camGlideTarget.zoom - camZoom) < 0.008
          ) {
            panU = camGlideTarget.u; panV = camGlideTarget.v; camZoom = camGlideTarget.zoom;
            camGlideTarget = null;
          }
        }

        if (cvMode === 'cell') {
          hideWorldBadges();
          renderCellView(nowMs * 0.001, dt || 0);
          return;
        }

        const epInfo = getSceneInfo();
        const epNum = epInfo.num;
        // 这张图的布局（地标 / 装饰 / 背景生物全部从 map_layouts.js 来；没写的东西就不画）
        const sceneLayout = epInfo.layout;
        const decor = sceneLayout.decor || {};
        const fauna = sceneLayout.fauna || {};
        const isWater = sceneLayout.view !== 'land';
        if (particlesLayout !== sceneLayout) initLayoutParticles(sceneLayout);
        // Real-clock delta (render may be called extra times on UI events, so don't trust dt here)
        const fxDt = snowFx.lastNow == null ? 0 : Math.max(0, Math.min(0.1, (nowMs - snowFx.lastNow) * 0.001));
        snowFx.lastNow = nowMs;
        const activeCrisisDef = epInfo.crisis ? getCrisisDef(epInfo.crisis) : null;
        const crisisVis = epInfo.crisis ? ((activeCrisisDef && activeCrisisDef.visual) || epInfo.crisis) : null;
        const isSnow = crisisVis === 'snowball';
        snowFx.t = isSnow ? Math.min(900, snowFx.t + fxDt) : 0;
        snowFx.coldK = isSnow ? Math.min(1, snowFx.coldK + fxDt / 4) : Math.max(0, snowFx.coldK - fxDt / 4);
        snowFx.frostP = isSnow ? Math.min(1, snowFx.frostP + fxDt / 90) : Math.max(0, snowFx.frostP - fxDt / 5);
        // Cold water: ambient animation runs up to 40% slower
        snowFx.clock = snowFx.clock == null ? nowMs * 0.001 : snowFx.clock + fxDt * (1 - 0.4 * snowFx.coldK);
        const t = snowFx.clock;
        // 连续四季权重：w[0] 春/暖水, w[1] 夏/洋流雨季, w[2] 秋/热泉暖风, w[3] 冬/寒流季风
        const smoothProg = stepVisualSeasonProgress(fxDt);
        const sw = getSeasonWeights(smoothProg);
        const wSpr = sw.w[0], wSum = sw.w[1], wAut = sw.w[2], wWin = sw.w[3];
        const minEp = (o) => !o || !(o.minEpoch > epNum);

        hiCtx.imageSmoothingEnabled = false;
        hiCtx.fillStyle = '#143844';
        hiCtx.fillRect(0, 0, HI_W, HI_H);

        // 1. Native 640x360 Option-A Ecological Epoch Base Map!
        const bgImg = IMG_POOL[epInfo.drawKey] || IMG_POOL[DEFAULT_SCENE];
        if (bgImg && bgImg.complete && bgImg.naturalWidth) {
          hiCtx.drawImage(bgImg, 0, 0, HI_W, HI_H);
        }

        // Transparent 416x234 procedural FX canvas (composited cleanly over 640x360 Option-A scene)
        wCtx.imageSmoothingEnabled = false;
        wCtx.clearRect(0, 0, WORLD_W, WORLD_H);

        // 2. Dynamic Pixel Water Caustics, Swaying Kelp, Coastal Ferns & Waterfall!
        if (decor.caustics && !isSnow) {
          const [cx0, cy0, cx1, cy1] = decor.caustics;
          const cw = Math.max(8, cx1 - cx0), ch = Math.max(8, cy1 - cy0);
          const rippleCol = crisisVis === 'oxidation'
            ? '#bef264'
            : (epNum === 1 ? 'rgba(153, 246, 228, 0.30)' : 'rgba(224, 255, 250, 0.65)');
          const rippleCount = epNum >= 3 ? 12 : 6;
          wCtx.fillStyle = rippleCol;
          for (let ri = 0; ri < rippleCount; ri++) {
            const rx = Math.round(cx0 + ((ri * 25 + Math.sin(t * 1.1 + ri) * 10) % cw));
            const ry = Math.round(cy0 + ((ri * 16 + Math.cos(t * 0.9 + ri * 1.3) * 6) % ch));
            const rw = 5 + Math.round((Math.sin(t * 2.2 + ri) + 1) * 3.5);
            wCtx.fillRect(rx, ry, rw, 1);
          }
        }

        // Subtle Swaying Leafy Seagrass Tips tucked onto Arch & Reef Rocks (layout decor.seagrass)
        if (decor.seagrass && minEp(decor.seagrass) && !isSnow) {
          const grassTufts = decor.seagrass.tufts || [];
          const swayAmp = 1.1 + 1.1 * wSum + 0.35 * wAut;
          for (let gi = 0; gi < grassTufts.length; gi++) {
            const [gx, gy, gph] = grassTufts[gi];
            [-2, 1].forEach((dx0, leafIdx) => {
              for (let s = 0; s < 7; s++) {
                const lx = gx + dx0 + Math.sin(t * 2.2 + (gph || 0) + leafIdx + s * 0.35) * (s * 0.28 * swayAmp);
                const ly = gy - s;
                pxDot(wCtx, lx, ly, s > 4 ? '#4ade80' : '#15803d', s < 3 ? 2 : 1, 1);
              }
            });
          }
        }

        // Coastal Swaying Ferns & Wildflowers (layout decor.ferns)
        if (decor.ferns && minEp(decor.ferns) && !epInfo.crisis) {
          (decor.ferns.spots || []).forEach(([fx, fy], idx) => {
            const sway = Math.round(Math.sin(t * 1.85 + idx) * (0.9 + 0.35 * wAut));
            pxDot(wCtx, fx + sway, fy, '#4ade80', 2, 2);
            pxDot(wCtx, fx - 1 + sway, fy - 1, wAut > 0.5 ? '#fde047' : '#bef264', 2, 1);
            if (idx % 2 === 0) pxDot(wCtx, fx + 2, fy - 1, wSpr > 0.4 ? '#fbcfe8' : '#fef08a', 1, 1);
          });
        }

        // Waterfall Cascade vs Frozen Snowball Icicles & Tidepool (layout decor.waterfall / tidepool)
        const wf = decor.waterfall;
        if (isSnow) {
          if (wf) {
            (wf.icicles || []).forEach((ix, k) => {
              const ih = 10 + (k % 2) * 6;
              wCtx.fillStyle = '#bae6fd';
              wCtx.fillRect(ix, wf.y0, 2, ih);
              pxDot(wCtx, ix, wf.y0 + ih, '#ffffff', 1, 3);
            });
          }
          // Brinicles, far (higher floor point) to near
          const brinicles = decor.brinicles || [];
          for (let i = 0; i < brinicles.length; i++) drawBrinicle(wCtx, brinicles[i], t);
        } else {
          if (wf) {
            const wfLen = Math.max(4, wf.y1 - wf.y0);
            for (let i = 0; i < waterfallDrops.length; i++) {
              const d = waterfallDrops[i];
              if (!state.paused) d.prog = (d.prog + dt * d.spd) % 1;
              const wy = wf.y0 + d.prog * wfLen;
              const wx = wf.x + d.lane * (0.6 + d.prog * 0.4);
              pxDot(wCtx, wx, wy, d.prog > 0.8 ? '#ffffff' : '#cffafe', 1, 3);
            }
          }
          if (decor.tidepool) {
            const [tpx, tpy] = decor.tidepool;
            for (let ri = 0; ri < 2; ri++) {
              const p = (t * 0.55 + ri * 0.5) % 1;
              const rx = Math.round(4 + p * 14);
              const ry = Math.round(2 + p * 6);
              wCtx.fillStyle = `rgba(235, 255, 255, ${(1 - p) * 0.65})`;
              wCtx.fillRect(tpx - rx, tpy, 2, 1);
              wCtx.fillRect(tpx + rx, tpy, 2, 1);
              wCtx.fillRect(tpx - Math.round(rx * 0.5), tpy - ry, rx, 1);
              wCtx.fillRect(tpx - Math.round(rx * 0.5), tpy + ry, rx, 1);
            }
          }
        }

        // Composite procedural ground/water FX onto 640x360 framebuffer BEFORE sprites
        flushWorldToHi();

        // 3. 引擎叠画的地标精灵（例如默认海底图的晶洞 geode；地图里已画好的地标不写 sprite）
        let drewLandmarkSparkle = false;
        for (const lm of (sceneLayout.landmarks || [])) {
          if (!lm.sprite || !isLandmarkActive(lm)) continue;
          const sImg = IMG_POOL[lm.sprite];
          if (!sImg || !sImg.complete || !sImg.naturalWidth) continue;
          const sw = lm.spriteSize || sImg.naturalWidth;
          const sh = lm.spriteSize || sImg.naturalHeight;
          const sSc = hoveredLandmarkAction === LANDMARK_ACTION[lm.role] ? 1.07 : 1.0;
          drawPixelOvalShadow(wCtx, lm.x, lm.y + Math.round(sh * 0.41), Math.round(sw * 0.36), 4);
          drawCrispSpritePx(wCtx, sImg, lm.x, lm.y, sw * sSc, sh * sSc, false, 1);
          for (let si = 0; si < 4; si++) {
            if (Math.sin(t * 4.0 + si * 1.7) > 0.25) {
              const sa = t * 1.1 + si * 1.57;
              pxDot(wCtx, lm.x + Math.cos(sa) * 13, lm.y - 4 + Math.sin(sa * 1.4) * 9, si % 2 === 0 ? '#fef08a' : '#f5d0fe', 2, 1);
              drewLandmarkSparkle = true;
            }
          }
        }
        if (drewLandmarkSparkle) flushWorldToHi();

        // 4. Epoch-Gated Prehistoric Marine Wildlife (layout fauna)
        if (fauna.trilobites && minEp(fauna.trilobites)) {
          for (let i = 0; i < trilobiteWalkers.length; i++) {
            const tr = trilobiteWalkers[i];
            const ang = t * tr.spd + tr.phase;
            const tx = tr.cx + Math.cos(ang) * tr.rx;
            const ty = tr.cy + Math.sin(ang) * tr.ry;
            drawPixelOvalShadow(wCtx, tx, ty + 5, 7, 2);
            drawCrispSpritePx(wCtx, IMG_POOL.trilobite, tx, ty, 22, 15, -Math.sin(ang) < 0, 1);
          }
        }

        const fishL = fauna.fish;
        if (fishL && minEp(fishL) && !isSnow) {
          const nFish = epNum >= (fishL.fullEpoch || 0) ? bgFishSchool.length : 2;
          const fx0 = fishL.x0, fspan = Math.max(10, fishL.x1 - fishL.x0);
          const fishSpdMult = 1.0 + 0.4 * wSum - 0.14 * wWin;
          for (let i = 0; i < nFish; i++) {
            const f = bgFishSchool[i];
            if (!state.paused) f.prog = (f.prog + dt * f.spd * fishSpdMult) % 1;
            const fx = f.dir > 0 ? (fx0 + f.prog * fspan) : (fx0 + fspan - f.prog * fspan);
            const fy = fishL.y + f.laneY + Math.sin(t * 2.1 + i * 1.4) * 3.6 + Math.cos(t * 3.4 + i) * 0.7;
            drawSwimmingSpritePx(wCtx, IMG_POOL[f.kind], fx, fy, 20, 14, t + i, 6.2, 1.0, f.dir < 0);
          }
        }

        const nauL = fauna.nautiloid;
        if (nauL && minEp(nauL)) {
          const nx = nauL.x + Math.sin(t * 0.48) * (nauL.ax || 0);
          const ny = nauL.y + Math.sin(t * 1.5) * (nauL.ay || 0);
          drawCrispSpritePx(wCtx, IMG_POOL.nautiloid, nx, ny, 26, 21, Math.cos(t * 0.48) < 0, 1);
        }
        const anoL = fauna.anomalocaris;
        if (anoL && minEp(anoL)) {
          const ax = anoL.x + Math.cos(t * 0.42) * (anoL.ax || 0);
          const ay = anoL.y + Math.sin(t * 0.84) * (anoL.ay || 0);
          drawSwimmingSpritePx(wCtx, IMG_POOL.anomalocaris, ax, ay, 34, 26, t, 5.5, 1.4, -Math.sin(t * 0.42) < 0);
        }

        if (fauna.jellyfish && minEp(fauna.jellyfish)) {
          (fauna.jellyfish.spots || []).forEach(([jx0, jy0, jph]) => {
            const ph = jph || 0;
            const jx = jx0 + Math.sin(t * 0.55 + ph) * 6;
            const jy = jy0 + Math.sin(t * 1.45 + ph) * 4;
            const c = 1 + Math.sin(t * 2.4 + ph) * 0.065;
            drawCrispSpritePx(wCtx, IMG_POOL.jellyfish, jx, jy, 26 * c, 35 / c, false, 0.94);
          });
        }

        // 5. Evolving Central Pixel Organism!
        const heroHover = hoveredLandmarkAction === 'cell' ? 1.06 : 1.0;
        const recoilBoost = (cellRecoil > 0 ? (1 + cellRecoil * 0.12) : 1) * heroHover;
        if (cellRecoil > 0) cellRecoil = Math.max(0, cellRecoil - dt * 7);
        const hp = getHeroWorldPos();
        drawEvolvingPixelOrganism(wCtx, hp.x, hp.y, t, recoilBoost);
        // Composite any procedural hero (rna/cell/volvox/medusa/pikaia/flora) & tiktaalik impulse dots
        flushWorldToHi();

        // 6. Rising Outlined Pixel Steam/Bubbles（起点来自 decor.ventBubbles / reefBubbles）
        const ventSpdMult = epNum === 1 ? 1.45 : (1.0 + 0.45 * wAut + 0.18 * wWin);
        for (let i = 0; i < ventBubbles.length; i++) {
          const b = ventBubbles[i];
          if (!state.paused) {
            b.y -= b.vy * ventSpdMult * dt;
            if (b.y < b.oy - 40) {
              b.y = b.oy;
              b.x = b.ox + (Math.random() - 0.5) * 9;
            }
          }
          const bx = b.x + Math.sin(t * 2.8 + b.phase) * 1.5;
          const isSpark = (epNum === 1 || wAut > 0.45 || wWin > 0.55) && b.warm;
          pxDot(wCtx, bx, b.y, isSpark ? '#fb923c' : (b.warm ? '#fde047' : '#e0f2fe'), b.sz, b.sz);
        }

        if (epNum >= 2 && !isSnow) {
          for (let i = 0; i < reefBubbles.length; i++) {
            const b = reefBubbles[i];
            if (!state.paused) {
              b.y -= b.vy * dt;
              if (b.y < b.oy - 28) {
                b.y = b.oy;
                b.x = b.ox + (Math.random() - 0.5) * 22;
              }
            }
            const bx = b.x + Math.cos(t * 2.3 + b.phase) * 1.2;
            pxDot(wCtx, bx, b.y, crisisVis === 'oxidation' ? '#bef264' : '#ccfbf1', 1, 1);
          }
        }

        // 7. Stage-Adapted Floating Boon & Viewport Encounter!
        const evoForFx = getEvoStage();
        const vTheme = getVesicleTheme(evoForFx, epInfo);
        if (vesicle.active) {
          const vx = Math.round(vesicle.x);
          const vy = Math.round(vesicle.y + Math.sin(t * 3.4) * 2.0 + Math.cos(t * 5.2) * 0.5);
          drawStageVesicle(wCtx, vx, vy, t, vTheme);
        }

        if (predator.active) {
          // Composite bubbles & floating boon vesicle before encounter shadow/sprite
          flushWorldToHi();
          const enc = getActiveEncounter();
          const isDecomp = enc.kind === 'decomp';
          const bobAmp = isDecomp ? 0 : (enc.kind === 'prey' ? 1.8 : 2.2);
          const py = predator.y + Math.sin(t * (enc.kind === 'prey' ? 5.6 : 4.6)) * bobAmp;
          const pScale = (hoveredLandmarkAction === 'phage' ? 1.08 : 1.0) * (1 + predator.hitFlash * 0.14);
          if (predator.hitFlash > 0) predator.hitFlash = Math.max(0, predator.hitFlash - dt * 10);
          const ew = (enc.w || 36) * (enc.scale || 1);
          const eh = (enc.h || 32) * (enc.scale || 1);
          drawPixelOvalShadow(wCtx, predator.x, predator.y + Math.round(eh * 0.44), Math.round(ew * 0.30), 3);

          const sprImg = imgReady(enc.sprite)
            ? IMG_POOL[enc.sprite]
            : (enc.fallbackSprite && imgReady(enc.fallbackSprite) ? IMG_POOL[enc.fallbackSprite] : null);
          if (sprImg) {
            if (enc.sprite === 'anomalocaris' || enc.sprite === 'tangfish' || enc.sprite === 'clownfish') {
              drawSwimmingSpritePx(wCtx, sprImg, predator.x, py, ew * pScale, eh * pScale, t, 6.0, 1.2, predator.flipX);
            } else {
              drawCrispSpritePx(wCtx, sprImg, predator.x, py, ew * pScale, eh * pScale, predator.flipX, 1);
            }
          } else {
            drawProceduralEncounter(wCtx, enc.sprite, predator.x, py, t, pScale, predator.flipX);
          }

          const badgeEl = document.getElementById('badgePhage');
          if (badgeEl) {
            const cls = enc.kind === 'threat'
              ? 'pixel-badge pixel-badge-danger'
              : (enc.kind === 'decomp' ? 'pixel-badge pixel-badge-decomp' : 'pixel-badge pixel-badge-hunt');
            if (badgeEl.className !== cls && !badgeEl.classList.contains('hidden')) badgeEl.className = cls;
            else if (badgeEl.classList.contains('hidden')) badgeEl.className = cls + ' hidden';
            const badgeText = enc.id === 'phage'
              ? `病毒 (再点 ${predator.hp} 下)`
              : (enc.kind === 'threat'
                ? `${enc.badgeVerb} (再点 ${predator.hp} 下)`
                : `${enc.badgeVerb} (剩 ${predator.hp} 下)`);
            if (badgeEl.textContent !== badgeText) badgeEl.textContent = badgeText;
          }
        }

        // Crisp click & encounter burst particles with 1px pixel motion trails
        for (let i = burstParticles.length - 1; i >= 0; i--) {
          const p = burstParticles[i];
          p.prevX = p.x;
          p.prevY = p.y;
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          p.vx *= Math.max(0.84, 1 - dt * 1.4);
          p.vy += 52 * dt;
          p.life -= dt;
          if (p.life <= 0) { burstParticles.splice(i, 1); continue; }
          if (p.life > 0.12 && p.prevX != null) {
            pxDot(wCtx, (p.x + p.prevX) * 0.5, (p.y + p.prevY) * 0.5, p.trailCol || p.col, 1, 1);
          }
          pxDot(wCtx, p.x, p.y, p.col, p.sz, p.sz);
        }

        // 8. Continuous Smooth Four-Season Weather & Ocean-Current Motes (zero abrupt snaps!)
        const landSeasonMode = isLandSeason(evoForFx, epInfo);
        if (isSnow) {
          for (let i = 0; i < Math.min(34, envMotes.length); i++) {
            const m = envMotes[i];
            if (!state.paused) {
              m.y = (m.y + m.vy * 1.4 * dt) % WORLD_H;
              m.x = (m.x + Math.sin(t + m.ph) * 6 * dt + WORLD_W) % WORLD_W;
            }
            pxDot(wCtx, m.x, m.y, i % 2 === 0 ? '#ffffff' : '#bae6fd', i % 5 === 0 ? 2 : 1, 1);
          }
        } else if (epInfo.crisis === 'permian' || epInfo.crisis === 'impact') {
          const isImpact = epInfo.crisis === 'impact';
          for (let i = 0; i < Math.min(34, envMotes.length); i++) {
            const m = envMotes[i];
            if (!state.paused) {
              m.y = (m.y + m.vy * (isImpact ? 1.15 : 0.85) * dt) % WORLD_H;
              m.x = (m.x + (isImpact ? 8.5 : 5.0) * dt) % WORLD_W;
            }
            const col = i % 4 === 0 ? '#fb923c' : (i % 7 === 0 ? '#fde047' : 'rgba(214, 211, 209, 0.55)');
            pxDot(wCtx, m.x, m.y, col, i % 6 === 0 ? 2 : 1, 1);
          }
        } else if (epNum === 1) {
          for (let i = 0; i < Math.min(18, envMotes.length); i++) {
            const m = envMotes[i];
            if (!state.paused) {
              m.y = (m.y + m.vy * 0.7 * dt) % WORLD_H;
              m.x = (m.x + 3.5 * dt) % WORLD_W;
            }
            pxDot(wCtx, m.x, m.y, i % 5 === 0 ? '#fb923c' : 'rgba(203, 213, 225, 0.42)', 1, 1);
          }
        } else {
          // 按 4 季节平滑权重分别淡入淡出：每季占用 envMotes 独立槽位 (0..11, 12..23, 24..35, 36..47)
          const nSpr = Math.round(12 * wSpr);
          for (let k = 0; k < nSpr && k < envMotes.length; k++) {
            const m = envMotes[k];
            if (!state.paused) {
              m.x = (m.x + (landSeasonMode ? m.vx * 0.55 : m.vx * 0.65) * dt) % WORLD_W;
              m.y = (m.y + Math.sin(t * 1.4 + m.ph) * 4.5 * dt + WORLD_H) % WORLD_H;
            }
            if (landSeasonMode) {
              // 春季晴暖：轻盈淡粉花瓣与暖光花粉
              pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#fbcfe8' : (k % 2 === 0 ? '#fef08a' : '#dcfce7'), k % 4 === 0 ? 2 : 1, 1);
            } else if (m.y > 42 && m.y < 205) {
              // 暖水春潮：浮游微藻与晶亮氧泡
              pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#bbf7d0' : '#99f6e4', 1, 1);
            }
          }

          const nSum = Math.round(12 * wSum);
          for (let k = 0; k < nSum && (12 + k) < envMotes.length; k++) {
            const m = envMotes[12 + k];
            if (!state.paused) {
              if (landSeasonMode) {
                m.y = (m.y + (m.vy * 3.8 + 44) * dt) % WORLD_H;
                m.x = (m.x + 15 * dt) % WORLD_W;
              } else {
                m.x = (m.x + m.vx * 1.85 * dt) % WORLD_W;
                m.y = (m.y + Math.sin(t * 1.8 + m.ph) * 2.5 * dt + WORLD_H) % WORLD_H;
              }
            }
            if (landSeasonMode) {
              // 丰沛雨季：细密斜雨丝
              pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#e0f2fe' : '#93c5fd', 1, 3);
            } else if (m.y > 46 && m.y < 200) {
              // 富营养洋流：流动营养微粒流
              pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#6ee7b7' : '#5eead4', k % 4 === 0 ? 2 : 1, 1);
            }
          }

          const nAut = Math.round(12 * wAut);
          for (let k = 0; k < nAut && (24 + k) < envMotes.length; k++) {
            const m = envMotes[24 + k];
            if (!state.paused) {
              m.x = (m.x + m.vx * 1.15 * dt) % WORLD_W;
              m.y = (m.y + (landSeasonMode ? m.vy * 0.45 : -m.vy * 0.35) * dt + WORLD_H) % WORLD_H;
            }
            if (landSeasonMode) {
              // 秋季暖风：金色孢子与飘落秋叶
              pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#f59e0b' : (k % 2 === 0 ? '#fde047' : '#fb923c'), k % 4 === 0 ? 2 : 1, 1);
            } else if (m.y > 42 && m.y < 210) {
              // 热泉活跃：上升暖金矿尘孢子
              pxDot(wCtx, m.x, m.y, k % 2 === 0 ? '#fde047' : '#fb923c', 1, 1);
            }
          }

          const nWin = Math.round(12 * wWin);
          for (let k = 0; k < nWin && (36 + k) < envMotes.length; k++) {
            const m = envMotes[36 + k];
            if (!state.paused) {
              m.y = (m.y + m.vy * (landSeasonMode ? 0.85 : 0.65) * dt) % WORLD_H;
              m.x = (m.x + Math.sin(t * 1.2 + m.ph) * 4.5 * dt + WORLD_W) % WORLD_W;
            }
            // 冬季寒流/清冷季风：清透淡蓝矿物雪 / 海洋雪
            pxDot(wCtx, m.x, m.y, k % 3 === 0 ? '#ffffff' : (k % 2 === 0 ? '#e0f2fe' : '#bae6fd'), k % 5 === 0 ? 2 : 1, 1);
          }
        }

        // 9. Authentic 4x4 Bayer Pixel-Dithered Sunbeams & Point Lights (Keeps 1px Outlines Razor-Sharp!)
        const flicker = 0.88 + 0.12 * Math.sin(t * 3.8);
        const ventStr = (epNum === 1 ? 0.58 : (0.40 + 0.20 * wAut + 0.16 * wWin)) * flicker;
        for (const lt of (sceneLayout.lights || [])) {
          drawBayerPixelLight(wCtx, lt[0], lt[1], lt[2], lt[3] || 'rgba(255, 165, 55, 0.34)', ventStr);
        }

        // 冬季暖意热泉与主角细胞生物荧光（crisp winter + cozy warm bioluminescence）
        if (wWin > 0.05 && !isSnow) {
          const bioGlow = 0.36 * wWin * (0.88 + 0.12 * Math.sin(t * 2.4));
          drawBayerPixelLight(wCtx, hp.x, hp.y, 24, 'rgba(254, 240, 138, 0.30)', bioGlow);
        }

        if (decor.sunbeams && decor.sunbeams.length && epNum >= 3 && !isSnow) {
          const beamIntensity = 0.22 + 0.24 * wSpr + 0.20 * wSum + 0.12 * wAut;
          drawBayerSunbeams(wCtx, t, beamIntensity, decor.sunbeams);
        }
        for (const lm of (sceneLayout.landmarks || [])) {
          if (lm.light && isLandmarkActive(lm)) {
            const [lx, ly, lr, lc] = lm.light;
            drawBayerPixelLight(wCtx, lx, ly, lr, lc || 'rgba(232, 162, 255, 0.30)', 0.45 + 0.08 * Math.sin(t * 2.8) + 0.08 * wWin);
          }
        }
        if (vesicle.active) {
          drawBayerPixelLight(wCtx, vesicle.x, vesicle.y, 13, vTheme.light || 'rgba(254, 240, 138, 0.40)', 0.55);
        }
        if (predator.active) {
          const enc = getActiveEncounter();
          const encLight = enc.kind === 'threat'
            ? 'rgba(251, 113, 133, 0.34)'
            : (enc.kind === 'decomp' ? 'rgba(52, 211, 153, 0.34)' : 'rgba(251, 191, 36, 0.36)');
          drawBayerPixelLight(wCtx, predator.x, predator.y, 17, encLight, 0.48);
        }
        // 鼠标指向地标时的光圈（lm.glow）；有精灵的地标自己会放大，不再加光圈
        if (hoveredLandmarkAction) {
          for (const lm of (sceneLayout.landmarks || [])) {
            if (LANDMARK_ACTION[lm.role] !== hoveredLandmarkAction || !lm.glow || lm.sprite || !isLandmarkActive(lm)) continue;
            drawBayerPixelLight(wCtx, lm.glow[0], lm.glow[1], lm.glow[2], LANDMARK_GLOW_COLOR[lm.role] || 'rgba(254, 240, 138, 0.35)', 0.55);
            break;
          }
        }

        // Composite foreground particles, weather motes, Bayer point lights & sunbeams onto 640x360 framebuffer
        flushWorldToHi();

        // 平滑连续四季环境色温润色（无危机遮罩时生效）
        if (!epInfo.crisis) {
          const pal = landSeasonMode
            ? [[254, 249, 195, 0.045], [110, 231, 183, 0.045], [251, 146, 60, 0.055], [147, 197, 253, 0.075]]
            : [[167, 243, 208, 0.040], [45, 212, 191, 0.048], [251, 191, 36, 0.052], [125, 211, 252, 0.082]];
          const rr = Math.round(pal[0][0] * wSpr + pal[1][0] * wSum + pal[2][0] * wAut + pal[3][0] * wWin);
          const gg = Math.round(pal[0][1] * wSpr + pal[1][1] * wSum + pal[2][1] * wAut + pal[3][1] * wWin);
          const bb = Math.round(pal[0][2] * wSpr + pal[1][2] * wSum + pal[2][2] * wAut + pal[3][2] * wWin);
          const aa = pal[0][3] * wSpr + pal[1][3] * wSum + pal[2][3] * wAut + pal[3][3] * wWin;
          if (aa > 0.005) {
            hiCtx.fillStyle = `rgba(${rr}, ${gg}, ${bb}, ${aa.toFixed(3)})`;
            hiCtx.fillRect(0, 0, HI_W, HI_H);
          }
        }
        if (snowFx.coldK > 0) {
          // Cold water: uniform mild desaturation + icy blue grade (fades in/out over ~4s)
          hiCtx.save();
          hiCtx.globalCompositeOperation = 'saturation';
          hiCtx.globalAlpha = 0.32 * snowFx.coldK;
          hiCtx.fillStyle = '#808080';
          hiCtx.fillRect(0, 0, HI_W, HI_H);
          hiCtx.globalCompositeOperation = 'multiply';
          hiCtx.globalAlpha = 0.5 * snowFx.coldK;
          hiCtx.fillStyle = '#cfe2f3';
          hiCtx.fillRect(0, 0, HI_W, HI_H);
          hiCtx.restore();
        }
        if (epochTransitionFlash > 0) {
          hiCtx.fillStyle = `rgba(254, 249, 195, ${(epochTransitionFlash * 0.25).toFixed(3)})`;
          hiCtx.fillRect(0, 0, HI_W, HI_H);
          epochTransitionFlash = Math.max(0, epochTransitionFlash - dt * 1.4);
        }

        // Blit Native 640 x 360 Option-A Composite Canvas to Screen with Nearest-Neighbor Scaling!
        const vt = getViewTransform();
        ctx2d.imageSmoothingEnabled = false;
        ctx2d.fillStyle = '#143844';
        ctx2d.fillRect(0, 0, vt.cw, vt.ch);
        ctx2d.drawImage(
          hiCanvas,
          0, 0, HI_W, HI_H,
          vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale)
        );

        // Edge frost sits on the "lens" (screen space), so it stays put while zooming/panning
        if (snowFx.frostP > 0) {
          if (!snowFx.frostStages) snowFx.frostStages = buildFrostStages();
          const k = Math.min(5, Math.floor(snowFx.frostP * 6 - 1e-6));
          ctx2d.drawImage(snowFx.frostStages[Math.max(0, k)], 0, 0, WORLD_W, WORLD_H, 0, 0, vt.cw, vt.ch);
        }

        // 地标小标签：位置和文字都来自地图布局（map_layouts.js）
        const usedBadges = {};
        for (const lm of (sceneLayout.landmarks || [])) {
          const elId = LANDMARK_BADGE_EL[lm.role];
          if (!elId || usedBadges[elId]) continue;
          usedBadges[elId] = true;
          const el = document.getElementById(elId);
          const txt = (epNum === 1 && lm.labelEarly) ? lm.labelEarly : lm.label;
          if (el && txt && el.textContent !== txt) el.textContent = txt;
          const bp = lm.badge || [lm.x, (lm.y || 0) - (lm.r || 20)];
          projectBadge(elId, bp[0], bp[1], isLandmarkActive(lm) && !!txt, vt);
        }
        for (const elId of Object.values(LANDMARK_BADGE_EL)) {
          if (!usedBadges[elId]) projectBadge(elId, 0, 0, false, vt);
        }
        const activeEnc = predator.active ? getActiveEncounter() : null;
        const badgeOffY = activeEnc ? Math.round((activeEnc.h || 32) * 0.5 + 8) : 23;
        projectBadge('badgePhage', predator.x, predator.y - badgeOffY, predator.active, vt);

        if (cvMode === 'enter' || cvMode === 'exit') {
          hideWorldBadges();
          blitCellTransition(vt, t, dt || 0);
          if (cellView.prog >= 1) finishCellTransition();
        }
      }

      // 分阶段漂浮机缘绘制（全 1px 深色描边）
      function drawStageVesicle(ctx, vx, vy, t, vTheme) {
        drawPixelOvalShadow(ctx, vx, vesicle.y + 9, 6, 2);
        if (vTheme.shape === 'berry') {
          // 成熟野果簇
          drawCelPixelSphere(ctx, vx - 3, vy + 1, 4, '#fed7aa', '#f97316', '#c2410c', '#431407');
          drawCelPixelSphere(ctx, vx + 3, vy + 1, 4, '#fef08a', '#fb923c', '#ea580c', '#431407');
          drawCelPixelSphere(ctx, vx, vy - 2, 4, '#fef9c3', '#ef4444', '#b91c1c', '#450a0a');
          pxDot(ctx, vx - 1, vy - 7, '#14532d', 4, 2);
          pxDot(ctx, vx, vy - 7, '#4ade80', 2, 1);
        } else if (vTheme.shape === 'sunmote') {
          // 阳光暖露
          drawCelPixelSphere(ctx, vx, vy, 5, '#fef9c3', '#bef264', '#16a34a', '#052e16');
          pxDot(ctx, vx - 1, vy - 7, '#052e16', 3, 3);
          pxDot(ctx, vx, vy - 6, '#fef9c3', 1, 2);
          pxDot(ctx, vx - 2, vy - 2, '#ffffff', 2, 1);
        } else if (vTheme.shape === 'plankton') {
          // 富营养浮游群
          drawCelPixelSphere(ctx, vx, vy, 4, '#ecfeff', '#38bdf8', '#0284c7', '#0c4a6e');
          drawCelPixelSphere(ctx, vx - 5, vy + 2, 3, '#fef9c3', '#fbbf24', '#d97706', '#451a03');
          drawCelPixelSphere(ctx, vx + 5, vy - 2, 3, '#ccfbf1', '#2dd4bf', '#0f766e', '#042f2e');
        } else if (vTheme.shape === 'spore') {
          // 腐殖营养团
          drawCelPixelSphere(ctx, vx - 2, vy + 1, 4, '#fef3c7', '#e7c27d', '#a16207', '#451a03');
          drawCelPixelSphere(ctx, vx + 3, vy, 4, '#fef9c3', '#f59e0b', '#b45309', '#451a03');
          pxDot(ctx, vx - 1, vy - 2, '#ffffff', 2, 1);
        } else {
          // 细胞时代：金色营养泡
          drawCelPixelSphere(ctx, vx, vy, 5, vTheme.hi, vTheme.mid, vTheme.lo, vTheme.border);
          pxDot(ctx, vx - 2, vy - 2, '#ffffff', 2, 1);
        }
        if (Math.sin(t * 5.0) > 0) pxDot(ctx, vx + 6, vy - 4, vTheme.spark || '#fef08a', 2, 1);
      }

      // 12 种新遭遇精灵的 1px 深色描边程序化像素后备（assets_manifest 登记 enc_*.webp 后自动切为精修精灵图）
      function drawProceduralEncounter(ctx, key, cx, cy, t, scale = 1, flipX = false) {
        const sc = Math.max(0.8, Math.min(1.3, scale || 1));
        ctx.save();
        ctx.translate(Math.round(cx), Math.round(cy));
        if (flipX) ctx.scale(-1, 1);
        if (Math.abs(sc - 1) > 0.02) ctx.scale(sc, sc);

        if (key === 'enc_eurypterid') {
          // 广翅鲎（海蝎）：分段深褐青甲壳 + 双螯 + 尾刺
          for (let i = -3; i <= 3; i++) {
            const w = Math.max(3, 8 - Math.abs(i));
            pxDot(ctx, i * 4 - 2, -Math.floor(w / 2) - 1, '#1c1917', 6, w + 2);
            pxDot(ctx, i * 4 - 1, -Math.floor(w / 2), i < 0 ? '#65a30d' : '#4d7c0f', 4, w);
            pxDot(ctx, i * 4 - 1, -Math.floor(w / 2), '#bef264', 2, 1);
          }
          // 游泳桨与前螯
          pxDot(ctx, -15, -6, '#1c1917', 6, 4); pxDot(ctx, -14, -5, '#a3e635', 4, 2);
          pxDot(ctx, -15, 2, '#1c1917', 6, 4);  pxDot(ctx, -14, 3, '#a3e635', 4, 2);
          pxDot(ctx, 13, -1, '#1c1917', 8, 3);  pxDot(ctx, 14, 0, '#d97706', 6, 1);
          pxDot(ctx, -9, -2, '#fef08a', 2, 2);
        } else if (key === 'enc_shark_early') {
          // 古鲨：流线青灰躯干 + 背鳍 + 月牙尾
          drawPixelCapsule(ctx, 0, 0, 28, 6, 0, '#cbd5e1', '#64748b', '#334155', '#0f172a', null);
          pxDot(ctx, -4, -11, '#0f172a', 7, 7); pxDot(ctx, -3, -10, '#475569', 5, 5);
          pxDot(ctx, 12, -8, '#0f172a', 6, 16); pxDot(ctx, 13, -6, '#64748b', 4, 12);
          pxDot(ctx, -10, 2, '#f8fafc', 14, 3);
          pxDot(ctx, -10, -2, '#0f172a', 2, 2); pxDot(ctx, -10, -2, '#fde047', 1, 1);
          pxDot(ctx, -4, -1, '#0f172a', 1, 4); pxDot(ctx, -2, -1, '#0f172a', 1, 4);
        } else if (key === 'enc_crab_prey') {
          // 小蟹与贝群
          drawCelPixelSphere(ctx, -3, 2, 7, '#fed7aa', '#fb923c', '#c2410c', '#431407');
          pxDot(ctx, -12, -3, '#431407', 5, 5); pxDot(ctx, -11, -2, '#f97316', 3, 3);
          pxDot(ctx, 3, -4, '#431407', 5, 5);   pxDot(ctx, 4, -3, '#f97316', 3, 3);
          pxDot(ctx, -6, -3, '#ffffff', 2, 2); pxDot(ctx, -5, -3, '#0f172a', 1, 1);
          pxDot(ctx, -1, -3, '#ffffff', 2, 2); pxDot(ctx, 0, -3, '#0f172a', 1, 1);
          // 旁边的贝壳
          drawCelPixelSphere(ctx, 10, 5, 4, '#fef9c3', '#e7e5e4', '#a8a29e', '#292524');
        } else if (key === 'enc_urchin') {
          // 啃藻海胆群
          for (let i = 0; i < 12; i++) {
            const a = (i / 12) * Math.PI * 2 + Math.sin(t * 2 + i) * 0.06;
            for (let r = 5; r <= 12; r++) {
              pxDot(ctx, Math.cos(a) * r - 1, Math.sin(a) * r - 1, '#1e1b4b', 3, 3);
              pxDot(ctx, Math.cos(a) * r, Math.sin(a) * r, r > 9 ? '#e9d5ff' : '#9333ea', 1, 1);
            }
          }
          drawCelPixelSphere(ctx, 0, 0, 7, '#d8b4fe', '#7e22ce', '#3b0764', '#1e1b4b');
          drawCelPixelSphere(ctx, 9, 5, 4, '#e9d5ff', '#9333ea', '#4c1d95', '#1e1b4b');
        } else if (key === 'enc_dragonfly') {
          // 巨脉蜻蜓（振翅）
          const flap = Math.round(Math.sin(t * 24) * 3);
          // 四片翼（1px 深边 + 浅青透亮纹）
          pxDot(ctx, -14, -6 + flap, '#064e3b', 13, 5); pxDot(ctx, -13, -5 + flap, '#cffafe', 11, 3);
          pxDot(ctx, 1, -6 - flap, '#064e3b', 13, 5);   pxDot(ctx, 2, -5 - flap, '#cffafe', 11, 3);
          pxDot(ctx, -11, 0 - flap, '#064e3b', 10, 4);  pxDot(ctx, -10, 1 - flap, '#a5f3fc', 8, 2);
          pxDot(ctx, 1, 0 + flap, '#064e3b', 10, 4);    pxDot(ctx, 2, 1 + flap, '#a5f3fc', 8, 2);
          // 细长翠绿身躯 + 复眼
          pxDot(ctx, -2, -7, '#052e16', 4, 18);
          pxDot(ctx, -1, -6, '#2dd4bf', 2, 16);
          pxDot(ctx, -3, -8, '#451a03', 6, 4);
          pxDot(ctx, -2, -7, '#fbbf24', 2, 2); pxDot(ctx, 1, -7, '#fbbf24', 2, 2);
        } else if (key === 'enc_arthropleura') {
          // 巨型掠食节肢（弯曲分节多足）
          for (let i = -4; i <= 4; i++) {
            const sx = i * 4;
            const sy = Math.round(Math.sin(t * 5 + i * 0.8) * 2);
            drawCelPixelSphere(ctx, sx, sy, i === -4 ? 5 : 4, '#fdba74', '#c2410c', '#7c2d12', '#291509');
            pxDot(ctx, sx, sy + 4, '#291509', 2, 4);
          }
          pxDot(ctx, -20, -2, '#291509', 4, 2); pxDot(ctx, -20, 2, '#291509', 4, 2);
          pxDot(ctx, -17, -2, '#fef08a', 2, 1);
        } else if (key === 'enc_raptor') {
          // 掠食恐龙（双足敏捷兽脚类）
          // 尾巴
          pxDot(ctx, 5, -3, '#291509', 14, 5); pxDot(ctx, 6, -2, '#b45309', 12, 3);
          // 躯干与头
          drawCelPixelSphere(ctx, 0, 0, 8, '#fde68a', '#d97706', '#92400e', '#291509');
          drawCelPixelSphere(ctx, -9, -7, 6, '#fed7aa', '#ea580c', '#9a3412', '#291509');
          pxDot(ctx, -16, -8, '#291509', 7, 5); pxDot(ctx, -15, -7, '#ea580c', 5, 3);
          pxDot(ctx, -11, -9, '#fef08a', 2, 2); pxDot(ctx, -11, -9, '#0f172a', 1, 1);
          // 斑纹与后腿
          pxDot(ctx, -2, -5, '#451a03', 2, 4); pxDot(ctx, 2, -4, '#451a03', 2, 4);
          const step = Math.round(Math.sin(t * 7) * 2);
          pxDot(ctx, -3, 7, '#291509', 4, 8 + step); pxDot(ctx, -2, 7, '#92400e', 2, 7 + step);
          pxDot(ctx, 2, 7, '#291509', 4, 8 - step);  pxDot(ctx, 3, 7, '#b45309', 2, 7 - step);
        } else if (key === 'enc_gazelle') {
          // 林间小兽 / 羚羊
          drawPixelCapsule(ctx, 0, 0, 20, 6, 0, '#fef3c7', '#d4a373', '#9c6644', '#422006', null);
          drawCelPixelSphere(ctx, -10, -6, 5, '#fef9c3', '#d4a373', '#9c6644', '#422006');
          pxDot(ctx, -11, -13, '#422006', 2, 5); pxDot(ctx, -8, -13, '#422006', 2, 5);
          pxDot(ctx, -12, -7, '#1c1917', 2, 2);
          pxDot(ctx, 7, -1, '#ffffff', 4, 4);
          const hop = Math.round(Math.sin(t * 9) * 2);
          pxDot(ctx, -7, 5, '#422006', 3, 8 + hop); pxDot(ctx, -6, 5, '#d4a373', 1, 7 + hop);
          pxDot(ctx, 5, 5, '#422006', 3, 8 - hop);  pxDot(ctx, 6, 5, '#d4a373', 1, 7 - hop);
        } else if (key === 'enc_hyena') {
          // 古鬣狗（斑点土褐）
          drawPixelCapsule(ctx, 0, 0, 22, 7, 0.1, '#fde68a', '#b08968', '#7f5539', '#291509', null);
          drawCelPixelSphere(ctx, -10, -4, 6, '#e6ccb2', '#b08968', '#6f4e37', '#291509');
          pxDot(ctx, -16, -3, '#291509', 5, 4); // 黑吻部
          pxDot(ctx, -11, -11, '#291509', 4, 4); pxDot(ctx, -10, -10, '#d4a373', 2, 2);
          pxDot(ctx, -11, -6, '#fef08a', 2, 2); pxDot(ctx, -11, -6, '#0f172a', 1, 1);
          [[-3, -2], [2, 1], [6, -2], [0, 3]].forEach(([dx, dy]) => pxDot(ctx, dx, dy, '#451a03', 2, 2));
          pxDot(ctx, -7, 6, '#291509', 3, 7); pxDot(ctx, 6, 6, '#291509', 3, 6);
        } else if (key === 'enc_beetle_pest') {
          // 啃叶虫群（两只带斑点鞘翅甲虫）
          const drawBug = (bx, by, r) => {
            drawCelPixelSphere(ctx, bx, by, r, '#bef264', '#65a30d', '#365314', '#14532d');
            pxDot(ctx, bx - r - 2, by - 2, '#14532d', 4, 4);
            pxDot(ctx, bx - 2, by - 1, '#451a03', 2, 2);
            pxDot(ctx, bx + 2, by + 1, '#451a03', 2, 2);
            pxDot(ctx, bx - r - 3, by - 3, '#14532d', 2, 1);
            pxDot(ctx, bx - r - 3, by + 2, '#14532d', 2, 1);
          };
          drawBug(-4, -1, 6);
          drawBug(8, 4, 5);
        } else if (key === 'enc_deadlog') {
          // 新倒枯木与残骸 / 腐叶堆
          drawPixelCapsule(ctx, 0, 2, 30, 7, -0.06, '#b08968', '#7f5539', '#582f0e', '#291509', null);
          // 树干断面年轮
          drawCelPixelSphere(ctx, -13, 3, 6, '#fef3c7', '#d4a373', '#9c6644', '#291509');
          pxDot(ctx, -14, 2, '#7f5539', 2, 2);
          // 苔藓与小木耳
          drawCelPixelSphere(ctx, -2, -5, 4, '#bef264', '#4ade80', '#15803d', '#052e16');
          drawCelPixelSphere(ctx, 7, -4, 4, '#fef9c3', '#f59e0b', '#b45309', '#451a03');
          drawCelPixelSphere(ctx, 11, -2, 3, '#fef3c7', '#fbbf24', '#92400e', '#451a03');
        } else if (key === 'enc_mold_rival') {
          // 竞争霉菌团（紫靛菌团与孢子囊）
          drawCelPixelSphere(ctx, 0, 3, 9, '#c4b5fd', '#7c3aed', '#4c1d95', '#1e1b4b');
          drawCelPixelSphere(ctx, -8, 5, 6, '#a5b4fc', '#6366f1', '#3730a3', '#1e1b4b');
          drawCelPixelSphere(ctx, 8, 5, 6, '#d8b4fe', '#9333ea', '#581c87', '#1e1b4b');
          [[-6, -7], [0, -10], [6, -6]].forEach(([dx, dy], i) => {
            pxDot(ctx, dx - 1, dy, '#1e1b4b', 3, 9);
            pxDot(ctx, dx, dy + 1, '#c4b5fd', 1, 7);
            drawCelPixelSphere(ctx, dx, dy, 3, '#f5d0fe', '#a855f7', '#581c87', '#1e1b4b');
            if (Math.sin(t * 4 + i) > 0) pxDot(ctx, dx + 3, dy - 3, '#e9d5ff', 1, 1);
          });
        } else {
          drawCelPixelSphere(ctx, 0, 0, 9, '#fef08a', '#f59e0b', '#b45309', '#451a03');
        }
        ctx.restore();
      }

      // 统一刷出视窗遭遇（支持随机按权重、按类型 'prey'|'threat'|'decomp'、或按精确 id）
      function spawnEncounter(kindOrId = null, opts = {}) {
        if (kindOrId === 'clear' || kindOrId === false) {
          predator.active = false;
          predator.forced = false;
          predator.cooldown = 18;
          refreshFastUI();
          return null;
        }
        const evo = getEvoStage();
        const scInfo = getSceneInfo();
        const pool = getEncounterPool(evo, scInfo.key);
        let enc = null;

        if (kindOrId && ENCOUNTERS[kindOrId]) {
          enc = ENCOUNTERS[kindOrId];
        } else if (kindOrId === 'threat' || kindOrId === 'prey' || kindOrId === 'decomp') {
          const matching = pool.filter(p => ENCOUNTERS[p.id] && ENCOUNTERS[p.id].kind === kindOrId);
          const pickFrom = matching.length
            ? matching
            : Object.values(ENCOUNTERS).filter(e => e.kind === kindOrId).map(e => ({ id: e.id, weight: 1 }));
          const totalW = pickFrom.reduce((s, p) => s + (p.weight || 1), 0);
          let r = Math.random() * totalW;
          let pickedId = pickFrom[0].id;
          for (const p of pickFrom) {
            r -= (p.weight || 1);
            if (r <= 0) { pickedId = p.id; break; }
          }
          enc = ENCOUNTERS[pickedId];
        } else {
          const totalW = pool.reduce((s, p) => s + (p.weight || 1), 0);
          let r = Math.random() * totalW;
          let pickedId = pool[0].id;
          for (const p of pool) {
            r -= (p.weight || 1);
            if (r <= 0) { pickedId = p.id; break; }
          }
          enc = ENCOUNTERS[pickedId] || ENCOUNTERS.phage;
        }
        if (!enc) return null;

        const hp = getHeroWorldPos();
        const z = getSwimZone();
        const ring = getActiveLayout().predatorRing || [62, 34];
        let sx = opts.x, sy = opts.y;
        if (typeof sx !== 'number' || typeof sy !== 'number') {
          if (enc.kind === 'threat') {
            const ang = (opts.forced ? 0.35 : Math.random() * Math.PI * 2);
            sx = hp.x + Math.cos(ang) * ring[0];
            sy = hp.y + Math.sin(ang) * ring[1];
          } else if (enc.kind === 'decomp') {
            const side = Math.random() < 0.5 ? -1 : 1;
            sx = hp.x + side * (46 + Math.random() * 24);
            sy = Math.min(z[3] - 6, Math.max(z[1] + 10, hp.y + 8 + (Math.random() - 0.5) * 18));
          } else {
            // prey inside swimZone, offset away from hero center
            sx = z[0] + 14 + Math.random() * Math.max(20, z[2] - z[0] - 28);
            sy = z[1] + 10 + Math.random() * Math.max(16, z[3] - z[1] - 20);
            if (Math.hypot(sx - hp.x, sy - hp.y) < 34) {
              sx = hp.x + (sx >= hp.x ? 48 : -48);
            }
          }
        }
        sx = Math.max(42, Math.min(WORLD_W - 42, sx));
        sy = Math.max(46, Math.min(WORLD_H - 34, sy));

        const baseHp = enc.id === 'phage' ? (state.techs.eukaryote ? 4 : 3) : (enc.hp || 3);
        predator.active = true;
        predator.id = enc.id;
        predator.kind = enc.kind;
        predator.x = sx;
        predator.y = sy;
        predator.maxHp = baseHp;
        predator.hp = baseHp;
        predator.maxTtl = enc.duration || 0;
        predator.ttl = enc.duration || 0;
        predator.autoTimer = 0;
        predator.hitFlash = 0;
        predator.moveTimer = 2.0 + Math.random() * 1.5;
        predator.stageKey = getEncounterStageKey(evo, scInfo.key);
        predator.forced = !!opts.forced;
        if (enc.kind === 'prey') {
          const ang = Math.random() * Math.PI * 2;
          const spd = 13 + Math.random() * 6;
          predator.vx = Math.cos(ang) * spd;
          predator.vy = Math.sin(ang) * (spd * 0.65);
          predator.flipX = predator.vx < 0;
        } else {
          predator.vx = 0;
          predator.vy = 0;
          predator.flipX = hp.x < sx;
        }

        if (!opts.silent && enc.appearLog) {
          addLog(enc.appearLog, enc.kind === 'threat' ? 'crisis' : 'info');
        }
        if (opts.forced) {
          refreshFastUI();
          if (ctx2d && pxCanvas) renderPixelScene(performance.now(), 0.016);
        }
        return {
          id: enc.id, kind: enc.kind, name: enc.name,
          x: Math.round(predator.x), y: Math.round(predator.y),
          hp: predator.hp, maxHp: predator.maxHp, ttl: predator.ttl
        };
      }

      function updateViewportEntities(dt) {
        if (!vesicle.active) {
          vesicle.cooldown -= dt;
          if (vesicle.cooldown <= 0) {
            vesicle.active = true;
            const z = getSwimZone();
            vesicle.x = z[0] + 12 + Math.random() * Math.max(1, z[2] - z[0] - 24);
            vesicle.y = z[1] + 8 + Math.random() * Math.max(1, z[3] - z[1] - 16);
            vesicle.vx = (Math.random() < 0.5 ? 1 : -1) * (5.0 + Math.random() * 3.5);
            vesicle.vy = (Math.random() - 0.5) * 3.2;
          }
        } else {
          vesicle.x += vesicle.vx * dt;
          vesicle.y += vesicle.vy * dt;
          const z = getSwimZone();
          if (vesicle.x < z[0] || vesicle.x > z[2]) vesicle.vx *= -1;
          if (vesicle.y < z[1] || vesicle.y > z[3]) vesicle.vy *= -1;
          vesicle.x = Math.max(z[0] - 2, Math.min(z[2] + 2, vesicle.x));
          vesicle.y = Math.max(z[1] - 2, Math.min(z[3] + 2, vesicle.y));
        }

        const hasDna = state.unlockedRes.dna && ((state.structures.organelle || 0) >= 2 || state.techs.nucleic_replication || evoFlagIn(state, 'multicell'));
        if (!hasDna) return;

        // 阶段/场景切换清理：若当前自然刷出的遭遇已不属于新阶段池，则安静离场并缩短刷新冷却
        if (predator.active && !predator.forced) {
          const curEvo = getEvoStage();
          const curSc = getSceneInfo().key;
          const curStageKey = getEncounterStageKey(curEvo, curSc);
          if (predator.stageKey && predator.stageKey !== curStageKey) {
            const curPool = getEncounterPool(curEvo, curSc);
            if (!curPool.some(p => p.id === predator.id)) {
              predator.active = false;
              predator.cooldown = Math.min(predator.cooldown || 8, 6);
              return;
            }
            predator.stageKey = curStageKey;
          }
        }

        if (!predator.active) {
          predator.cooldown -= dt;
          if (predator.cooldown <= 0) {
            spawnEncounter(null, { silent: false, forced: false });
          }
        } else {
          const enc = getActiveEncounter();
          const hp = getHeroWorldPos();
          if (enc.kind === 'threat') {
            const dx = hp.x - predator.x;
            const dy = hp.y - predator.y;
            const dist = Math.hypot(dx, dy);
            if (dist > 32) {
              predator.x += (dx / dist) * 7.5 * dt;
              predator.y += (dy / dist) * 6.0 * dt;
            }
            if (Math.abs(dx) > 2) predator.flipX = dx < 0;
          } else if (enc.kind === 'prey') {
            predator.moveTimer -= dt;
            if (predator.moveTimer <= 0) {
              predator.moveTimer = 2.0 + Math.random() * 2.0;
              const ang = Math.random() * Math.PI * 2;
              const spd = 12 + Math.random() * 8;
              predator.vx = Math.cos(ang) * spd;
              predator.vy = Math.sin(ang) * (spd * 0.65);
            }
            predator.x += predator.vx * dt;
            predator.y += predator.vy * dt;
            const z = getSwimZone();
            if (predator.x < z[0] + 6) { predator.x = z[0] + 6; predator.vx = Math.abs(predator.vx); }
            if (predator.x > z[2] - 6) { predator.x = z[2] - 6; predator.vx = -Math.abs(predator.vx); }
            if (predator.y < z[1] + 6) { predator.y = z[1] + 6; predator.vy = Math.abs(predator.vy); }
            if (predator.y > z[3] - 6) { predator.y = z[3] - 6; predator.vy = -Math.abs(predator.vy); }
            if (Math.abs(predator.vx) > 0.5) predator.flipX = predator.vx < 0;

            if (predator.maxTtl > 0) {
              predator.ttl -= dt;
              if (predator.ttl <= 0) {
                predator.active = false;
                predator.forced = false;
                predator.cooldown = 16 + Math.random() * 12;
                return;
              }
            }
          } else if (enc.kind === 'decomp') {
            if (predator.maxTtl > 0) {
              predator.ttl -= dt;
              if (predator.ttl <= 0) {
                predator.active = false;
                predator.forced = false;
                predator.cooldown = 16 + Math.random() * 12;
                return;
              }
            }
          }

          const defLv = getDefenseLevel();
          if (defLv > 0) {
            const autoRate = enc.kind === 'threat' ? (0.48 + defLv * 0.35) : (0.14 + defLv * 0.11);
            predator.autoTimer += dt * autoRate;
            if (predator.autoTimer >= 1) {
              predator.autoTimer = 0;
              hitPredator(undefined, undefined, true);
            }
          }
        }
      }

      /* =====================================================================
       * 5. 2.5D PIXEL WORLD HIT-TESTING & CLICK ACTIONS (416 x 234 Space)
       * ===================================================================== */
      function spawnFloat(text, color, clientX, clientY) {
        const stage = document.getElementById('bioStage');
        const rect = stage.getBoundingClientRect();
        let x = rect.width * 0.5 + (Math.random() - 0.5) * 32;
        let y = rect.height * 0.46 + (Math.random() - 0.5) * 14;
        if (typeof clientX === 'number' && typeof clientY === 'number') {
          x = Math.max(36, Math.min(rect.width - 36, clientX - rect.left));
          y = Math.max(18, Math.min(rect.height - 18, clientY - rect.top));
        }
        const el = document.createElement('div');
        el.className = 'floating-text mono';
        el.style.left = x + 'px';
        el.style.top = y + 'px';
        el.style.color = color;
        el.textContent = text;
        stage.appendChild(el);
        setTimeout(() => el.remove(), 840);
      }

      function getClickBonusMult() {
        let add = 0;
        for (const d of STRUCTURES) {
          if (d.clickPct) add += (state.structures[d.id] || 0) * d.clickPct;
        }
        let m = 1 + add;
        m *= evoEffect('click');
        m *= genusFx('click');
        return m;
      }

      // 地标 role → 点击动作 / 画面小标签元素 / 需要先解锁的资源
      const LANDMARK_ACTION = { rna: 'rna_vent', protein: 'protein', dna: 'dna', biomass: 'biomass' };
      const LANDMARK_BADGE_EL = { rna: 'badgeVent', protein: 'badgeMineral', dna: 'badgeReef', biomass: 'badgeShore' };
      const LANDMARK_NEEDS_RES = { protein: 'protein', biomass: 'biomass' };
      const LANDMARK_GLOW_COLOR = {
        rna: 'rgba(254, 215, 102, 0.35)', dna: 'rgba(153, 246, 228, 0.35)',
        biomass: 'rgba(254, 240, 138, 0.35)', protein: 'rgba(232, 162, 255, 0.35)'
      };

      function isLandmarkActive(lm) {
        const need = LANDMARK_NEEDS_RES[lm.role];
        return !need || !!state.unlockedRes[need];
      }

      function landmarkHit(lm, wx, wy) {
        if (lm.rect) {
          const [x0, y0, x1, y1] = lm.rect;
          if (wx >= x0 && wx <= x1 && wy >= y0 && wy <= y1) return true;
        }
        if (typeof lm.x === 'number' && typeof lm.y === 'number' && lm.r && Math.hypot(wx - lm.x, wy - lm.y) < lm.r) return true;
        for (const h of (lm.hits || [])) {
          if (Math.hypot(wx - h[0], wy - h[1]) < h[2]) return true;
        }
        return false;
      }

      function getSwimZone() {
        return getActiveLayout().swimZone || [138, 100, 250, 162];
      }

      // 地标中心（爆点 / 镜头用）
      function landmarkCenter(lm) {
        if (lm.burst) return { x: lm.burst[0], y: lm.burst[1] };
        if (typeof lm.x === 'number') return { x: lm.x, y: lm.y };
        if (lm.rect) return { x: (lm.rect[0] + lm.rect[2]) / 2, y: (lm.rect[1] + lm.rect[3]) / 2 };
        return getHeroWorldPos();
      }

      function hitTestPixelWorld(wx, wy) {
        if (predator.active && Math.hypot(wx - predator.x, wy - predator.y) < 24) return 'phage';
        if (vesicle.active && Math.hypot(wx - vesicle.x, wy - vesicle.y) < 15) return 'vesicle';
        const lms = (getActiveLayout().landmarks || []).filter(lm => LANDMARK_ACTION[lm.role] && isLandmarkActive(lm));
        for (const lm of lms) {
          if (lm.front && landmarkHit(lm, wx, wy)) return LANDMARK_ACTION[lm.role];
        }
        const hp = getHeroWorldPos();
        if (Math.hypot(wx - hp.x, wy - hp.y) < 28) return 'cell';
        for (const lm of lms) {
          if (!lm.front && landmarkHit(lm, wx, wy)) return LANDMARK_ACTION[lm.role];
        }
        return null;
      }

      function landmarkBurst(role, color, count) {
        const lm = getLandmark(role);
        const c = lm ? landmarkCenter(lm) : getHeroWorldPos();
        spawnPixelBurst(c.x, c.y, color, count);
      }

      // 点击爆点：落在主角身上（解决旧版在世界左上角炸开的问题）
      function heroBurst(color, count) {
        const hp = getHeroWorldPos();
        spawnPixelBurst(hp.x, hp.y, color, count);
      }

      function clickRna(clientX, clientY, wx, wy) {
        cellRecoil = 1;
        if (typeof wx !== 'number') { const hp = getHeroWorldPos(); wx = hp.x; wy = hp.y; }
        const base = evoEffect('click_rna_base');
        const gain = base * getClickBonusMult() * pEvoRapidMult();
        const added = addResource('rna', gain);
        AudioFX.tap(480 + Math.random() * 60, 0.05, 'triangle', 0.035);
        spawnPixelBurst(wx, wy, '#2dd4bf', 9);
        spawnFloat(added > 0 ? `+${fmt(added)} RNA` : 'RNA 已满', added > 0 ? '#0f766e' : '#b45309', clientX, clientY);
        refreshFastUI();
      }

      function getDnaClickCost() {
        return Number((2 * evoEffect('dna_click_cost')).toFixed(2));
      }

      function getDnaClickGain() {
        return evoEffect('dna_click_gain') * getClickBonusMult();
      }

      function clickDna(clientX, clientY, wx, wy) {
        if (typeof wx !== 'number') {
          const lm = getLandmark('dna');
          const c = lm ? landmarkCenter(lm) : getHeroWorldPos();
          wx = c.x; wy = c.y;
        }
        const rnaNeed = getDnaClickCost();
        const dnaGain = getDnaClickGain();
        const caps = getCaps();
        if (state.resources.rna < rnaNeed) {
          spawnFloat(`需 ${rnaNeed} RNA`, '#c2410c', clientX, clientY);
          return;
        }
        if (state.resources.dna >= caps.dna) {
          spawnFloat('DNA 已满', '#b45309', clientX, clientY);
          return;
        }
        state.resources.rna -= rnaNeed;
        const added = addResource('dna', dnaGain);
        AudioFX.tap(610 + Math.random() * 50, 0.055, 'triangle', 0.04);
        spawnPixelBurst(wx, wy, '#fbbf24', 9);
        spawnFloat(`+${fmt(added)} DNA`, '#b45309', clientX, clientY);
        refreshFastUI();
      }

      function clickProteinLandmark(clientX, clientY) {
        if (!state.unlockedRes.protein) return;
        if (state.resources.rna < 1.5) {
          spawnFloat('需 1.5 RNA', '#c2410c', clientX, clientY);
          return;
        }
        const caps = getCaps();
        if (state.resources.protein >= caps.protein) {
          spawnFloat('蛋白质已满', '#b45309', clientX, clientY);
          return;
        }
        state.resources.rna -= 1.5;
        const added = addResource('protein', 1.1 * getClickBonusMult());
        AudioFX.tap(530 + Math.random() * 40, 0.05, 'triangle', 0.038);
        landmarkBurst('protein', '#fb923c', 10);
        spawnFloat(`+${fmt(added)} 蛋白质`, '#c2410c', clientX, clientY);
        refreshFastUI();
      }

      function clickShoreLandmark(clientX, clientY) {
        if (!state.unlockedRes.biomass) return;
        if (state.resources.atp < 2) {
          spawnFloat('需 2 ATP', '#a16207', clientX, clientY);
          return;
        }
        const caps = getCaps();
        if (state.resources.biomass >= caps.biomass) {
          spawnFloat('生物质已满', '#3f6212', clientX, clientY);
          return;
        }
        state.resources.atp -= 2;
        const added = addResource('biomass', 1.4 * getClickBonusMult());
        AudioFX.tap(430 + Math.random() * 50, 0.06, 'triangle', 0.04);
        landmarkBurst('biomass', '#84cc16', 10);
        spawnFloat(`+${fmt(added)} 生物质`, '#3f6212', clientX, clientY);
        refreshFastUI();
      }

      function hitPredator(clientX, clientY, isAuto = false) {
        if (!predator.active) return;
        const enc = getActiveEncounter();
        predator.hp -= 1;
        predator.hitFlash = 1;
        spawnPixelBurst(predator.x, predator.y, enc.hitColor || '#e11d48', 8);

        if (predator.hp > 0) {
          AudioFX.tap(enc.kind === 'threat' ? 320 : 510, 0.05, enc.kind === 'threat' ? 'square' : 'triangle', 0.032);
          // 猎物被点中时灵巧躲闪跳跃一小段距离，增加追捕手感
          if (enc.kind === 'prey' && !isAuto) {
            const z = getSwimZone();
            const hopAng = Math.random() * Math.PI * 2;
            const hopDist = 22 + Math.random() * 14;
            predator.x = Math.max(z[0] + 8, Math.min(z[2] - 8, predator.x + Math.cos(hopAng) * hopDist));
            predator.y = Math.max(z[1] + 8, Math.min(z[3] - 8, predator.y + Math.sin(hopAng) * hopDist));
            predator.vx = Math.cos(hopAng) * 16;
            predator.vy = Math.sin(hopAng) * 10;
            predator.flipX = predator.vx < 0;
          }
          const hitCol = enc.kind === 'threat' ? '#be123c' : (enc.kind === 'decomp' ? '#047857' : '#b45309');
          if (!isAuto) spawnFloat(`${enc.hitMsg} (${predator.hp}/${predator.maxHp})`, hitCol, clientX, clientY);
          refreshFastUI();
          return;
        }

        predator.active = false;
        predator.forced = false;
        predator.cooldown = enc.kind === 'threat' ? (32 + Math.random() * 16) : (22 + Math.random() * 14);
        spawnPixelBurst(predator.x, predator.y, '#fbbf24', 14);

        const caps = getCaps();
        const structLootBonus = getLootStructBonus(enc.kind);
        const phagoBonus = evoEffect('loot') * genusFx('loot');
        const mult = structLootBonus * phagoBonus;

        const drops = [];
        if (enc.id === 'phage') {
          const rLoot = Math.max(6, Math.round(caps.rna * 0.05 * mult));
          const dLoot = Math.max(4, Math.round(caps.dna * 0.045 * mult));
          addResource('rna', rLoot);
          addResource('dna', dLoot);
          drops.push({ res: 'rna', amt: rLoot }, { res: 'dna', amt: dLoot });
        } else {
          let poolRes = (enc.lootRes || ['protein', 'biomass']).filter(r => state.unlockedRes[r]);
          if (!poolRes.length) poolRes = ['rna', 'dna'];
          const pcts = enc.kind === 'threat' ? [0.045, 0.04, 0.035] : [0.05, 0.045, 0.04];
          const mins = [7, 5, 4];
          poolRes.forEach((r, idx) => {
            const p = pcts[Math.min(idx, pcts.length - 1)];
            const amt = Math.max(mins[Math.min(idx, mins.length - 1)], Math.round((caps[r] || 100) * p * mult));
            addResource(r, amt);
            drops.push({ res: r, amt });
          });
        }

        AudioFX.chord();
        const mainDrop = drops[0] || { res: 'dna', amt: 5 };
        const floatCol = enc.kind === 'threat' ? '#be123c' : (enc.kind === 'decomp' ? '#047857' : '#b45309');
        spawnFloat(`${isAuto ? enc.autoMsg : enc.winMsg} +${fmt(mainDrop.amt)} ${RESOURCES[mainDrop.res]?.name || mainDrop.res}!`, floatCol, clientX, clientY);
        const dropText = drops.map(d => `+${fmt(d.amt)} ${RESOURCES[d.res]?.name || d.res}`).join('、');
        const logPrefix = isAuto ? `${enc.autoMsg}完成「${enc.name}」` : `${enc.winMsg}「${enc.name}」`;
        addLog(`${logPrefix}，收获 ${dropText}！`, enc.kind === 'threat' ? 'crisis' : 'info');
        refreshFastUI();
      }

      function collectVesicle(wx, wy, clientX, clientY) {
        if (!vesicle.active) return false;
        vesicle.active = false;
        vesicle.cooldown = 22 + Math.random() * 14;
        const vTheme = getVesicleTheme(getEvoStage(), getSceneInfo());
        const caps = getCaps();
        const phago = evoEffect('loot') * genusFx('loot');
        const rGain = Math.max(6, Math.floor(caps.rna * 0.06 * phago));
        const dGain = Math.max(3, Math.floor(caps.dna * 0.05 * phago));
        addResource('rna', rGain);
        addResource('dna', dGain);
        state.activeBuff = { name: vTheme.buffName || '加速 ×1.15', mult: 1.15, remainingSec: 12 };
        AudioFX.chord();
        if (typeof wx === 'number' && typeof wy === 'number') {
          spawnPixelBurst(wx, wy, vTheme.mid || '#fbbf24', 12);
        }
        spawnFloat(`+${fmt(rGain)} RNA · +${fmt(dGain)} DNA`, '#b45309', clientX, clientY);
        addLog(`${vTheme.logVerb}：+${fmt(rGain)} RNA、+${fmt(dGain)} DNA，12 秒内产出 ×1.15！`, 'info');
        refreshFastUI();
        return true;
      }

      function handlePixelCanvasClick(e) {
        if (dragMoved) return;
        if (cellView.mode === 'enter' || cellView.mode === 'exit') return;
        if (cellView.mode === 'cell') { handleCellViewClick(e); return; }
        const { wx, wy } = screenClientToWorld(e.clientX, e.clientY);
        const hit = hitTestPixelWorld(wx, wy);
        if (hit === 'phage') { hitPredator(e.clientX, e.clientY, false); return; }
        if (hit === 'vesicle') {
          collectVesicle(wx, wy, e.clientX, e.clientY);
          return;
        }
        if (hit === 'protein') { clickProteinLandmark(e.clientX, e.clientY); return; }
        if (hit === 'dna') { clickDna(e.clientX, e.clientY, wx, wy); return; }
        if (hit === 'biomass') { clickShoreLandmark(e.clientX, e.clientY); return; }
        if (hit === 'cell') {
          enterCellView();
          return;
        }
        clickRna(e.clientX, e.clientY, wx, wy);
      }

      /* =====================================================================
       * 6. PERSISTENT-DOM UI ENGINE (Fixes Click-Swallowing Bug 100%!)
       * ===================================================================== */
      let structGridSignature = '';
      let retiredStructsSig = '';
      let quickTechSignature = '';

      function pruneRetiredQueueItems() {
        const tierInfo = getActiveStructureTier(state, getEvoStage());
        const before = state.queue.length;
        state.queue = state.queue.filter((item) => {
          if (item.kind !== 'struct') return true;
          const d = STRUCT_BY_ID[item.id];
          return !!(d && d.eraTier === tierInfo.tier && d.realm === tierInfo.realm);
        });
        return before - state.queue.length;
      }

      // 危机由节点数据触发：走过的节点带 crisis，且该危机的 requires 都已解决
      function getPendingCrisis(s = state) {
        for (const id of getEvoPath(s)) {
          const n = EVO_BY_ID[id];
          const cid = n && n.crisis;
          const c = cid && getCrisisDef(cid, s);
          if (!c || s.resolvedCrises[cid]) continue;
          if ((c.requires || []).every(r => !!s.resolvedCrises[r])) return cid;
        }
        return null;
      }

      function startCrisis(cid, silent = false) {
        const c = getCrisisDef(cid);
        if (!c) return;
        state.activeCrisis = cid;
        if (typeof c.ageMa === 'number') state.ageMa = Math.min(state.ageMa, c.ageMa);
        if (silent) return;
        AudioFX.alert();
        (c.startLogs || []).forEach(line => addLog(line, 'crisis'));
        if (c.toast) showToast(c.toast);
      }

      function triggerCrisisIfReady() {
        if (state.activeCrisis) return;
        const cid = getPendingCrisis();
        if (cid) startCrisis(cid);
      }

      function resolveActiveCrisis() {
        if (!state.activeCrisis) return;
        const c = getCrisisDef(state.activeCrisis);
        const cost = getCrisisCost(c);
        if (!c || !c.canResolve(state) || !canAfford(cost)) return;
        payCost(cost);
        state.resolvedCrises[c.id] = true;
        state.activeCrisis = null;
        AudioFX.chord();
        heroBurst('#34d399', 18);
        addLog(`★ 跨越演化大过滤器：${c.rewardLog}`, 'milestone');
        showToast('大灭绝危机成功化解，获得永久演化增益！');
        triggerCrisisIfReady(); // Immediately check if next crisis is queued!
        renderAllPanels(true);
      }

      // 选分岔（印记 / 界）：直接走那个节点；同组其它选项永久锁死
      function chooseMutation(groupId, optId) {
        const n = EVO_BY_ID[optId];
        if (!n || n.kind !== 'fork' || (groupId && n.group !== groupId)) return;
        takeEvoNode(optId);
      }

      /* 走一个进化节点（里程碑或分岔选项）—— 所有进化都从这里过：
       * 付钱 → 标记 → 解锁资源 → 时钟拨到节点年代 → 日志 / 特效 → 危机 → 选下一个目标 */
      function takeEvoNode(id, opts = {}) {
        const n = EVO_BY_ID[id];
        if (!n || state.techs[id]) return false;
        if (!isNodeAvailable(n)) return false;
        const cost = getNodeCost(n);
        if (!opts.free) {
          if (!canAfford(cost)) return false;
          payCost(cost);
        }
        const prevTier = getActiveStructureTier(state);
        state.techs[id] = true;
        if (!Array.isArray(state.evoPath)) state.evoPath = [];
        state.evoPath.push(id);
        (n.unlockRes || []).forEach(r => { state.unlockedRes[r] = true; });
        if (typeof n.ageMa === 'number') state.ageMa = Math.min(state.ageMa, n.ageMa);
        if (n.isLeaf && n.species) {
          state.inspectedSpeciesId = n.species;
          const sp = getSpeciesDef(n.species);
          // 按物种习性给一个更贴切的默认初始地形（玩家仍可随时在种族页改选）
          if (sp && !state.speciesFinalized) {
            const defHab = getRecommendedHabitat(sp);
            if (defHab) {
              state.selectedHabitatId = defHab;
              state.traits.habitat = defHab;
            }
          }
        }
        if (typeof n.onTake === 'function') {
          try { n.onTake(state, { silent: !!opts.silent }); } catch (err) { console.warn('[starfire] onTake 出错', id, err); }
        }

        const nextEvo = getEvoStage();
        const nextTier = getActiveStructureTier(state, nextEvo);
        const tierChanged = nextTier.tier !== prevTier.tier || nextTier.realm !== prevTier.realm;
        if (tierChanged) {
          pruneRetiredQueueItems();
        }
        // 切换时代/场景时若当前视窗遭遇已不适配新阶段池，则安静离场
        if (predator.active && !predator.forced) {
          const newPool = getEncounterPool(nextEvo, getSceneInfo().key);
          if (!newPool.some(p => p.id === predator.id)) {
            predator.active = false;
            predator.cooldown = Math.min(predator.cooldown || 8, 6);
          }
        }

        if (opts.silent) return true;

        AudioFX.chord();
        heroBurst(n.isLeaf ? '#34d399' : (n.kind === 'fork' ? '#f59e0b' : '#fbbf24'), n.isLeaf ? 22 : (n.kind === 'fork' ? 16 : 18));
        if (n.kind === 'fork') {
          const g = EVO_GROUPS[n.group];
          const locked = EVO_NODES.filter(x => x.group === n.group && x.id !== n.id).map(x => `「${x.name}」`).join('');
          addLog(`${g && g.big ? '走上新道路' : (g && g.imprint ? '进化印记定型' : '路线分岔')}：【${n.name}】—— ${n.effectDesc || n.desc}。${locked ? locked + '这条路再也回不去了。' : ''}`, 'milestone');
          showToast(n.isLeaf ? `抵达终点物种：${(getSpeciesDef(n.species) || n).name}` : `已选择：${n.name}`);
        } else {
          addLog(`阶段突破【${n.name}】：${n.desc}`, 'milestone');
          showToast(n.isLeaf ? `抵达终点物种：${(getSpeciesDef(n.species) || n).name}` : `演化突破：${n.name}`);
        }
        if (tierChanged) {
          addLog(`身体构造迈入新阶【${nextTier.title}】！前代构造已固化为底层基础（产出永久保留），全新躯体构造已从头开放！`, 'milestone');
        }
        if (n.takeLog) addLog(n.takeLog, 'milestone');

        const nextNode = EVO_NODES.find(x => isNodeAvailable(x));
        if (nextNode) state.selectedTechId = nextNode.id;

        triggerCrisisIfReady();
        renderSpeciesPanel();
        renderAllPanels(true);
        return true;
      }

      function enqueueItem(kind, id, label) {
        const maxQ = getMaxQueue();
        if (state.queue.length >= maxQ) {
          showToast(`演化队列最多容纳 ${maxQ} 项`);
          return;
        }
        state.queue.push({ kind, id, label });
        AudioFX.tap(520, 0.04, 'triangle', 0.03);
        renderQueue();
      }

      function handleStructureAction(structId, forceQueue = false) {
        const def = STRUCT_BY_ID[structId];
        if (!def) return;
        const evo = getEvoStage();
        const tierInfo = getActiveStructureTier(state, evo);
        if (def.eraTier !== tierInfo.tier || def.realm !== tierInfo.realm || !def.unlocked(state)) return;
        const disp = getStructureDisplay(def, evo);
        if (forceQueue || state.queueMode || holdQKey) {
          enqueueItem('struct', def.id, disp.name);
          return;
        }
        const bulk = getBulkInfo(def);
        if (!bulk.affordable) return;
        payCost(bulk.cost);
        const prev = state.structures[structId] || 0;
        state.structures[structId] = prev + bulk.count;
        cellRecoil = 1;
        heroBurst('#0d9488', 10);
        AudioFX.tap(390 + state.structures[structId] * 16, 0.07, 'triangle', 0.045);

        if (prev === 0) {
          addLog(`首次演化出「${disp.name}」：${disp.desc}`, 'milestone');
        }
        renderAllPanels(true);
      }

      function handleTechAction(techId, forceQueue = false) {
        const tech = EVO_BY_ID[techId];
        if (!tech || state.techs[techId]) return;
        // 分岔选项不能排队（要玩家当场拿主意）
        if (tech.kind === 'tech' && (forceQueue || state.queueMode || holdQKey)) {
          enqueueItem('tech', tech.id, `突破: ${tech.name}`);
          return;
        }
        takeEvoNode(techId);
      }

      function processQueue() {
        if (!state.queue.length) return;
        const head = state.queue[0];
        if (head.kind === 'struct') {
          const def = STRUCT_BY_ID[head.id];
          const evo = getEvoStage();
          const tierInfo = getActiveStructureTier(state, evo);
          if (!def || def.eraTier !== tierInfo.tier || def.realm !== tierInfo.realm) {
            state.queue.shift();
            renderQueue();
            return;
          }
          if (!def.unlocked(state)) return;
          const stepCost = getStructureSingleCost(def, 0);
          if (canAfford(stepCost)) {
            const disp = getStructureDisplay(def, evo);
            payCost(stepCost);
            state.structures[def.id] = (state.structures[def.id] || 0) + 1;
            state.queue.shift();
            AudioFX.tap(460, 0.05, 'triangle', 0.035);
            addLog(`队列自动完成：「${disp.name}」升至 Lv.${state.structures[def.id]}`, 'info');
            renderAllPanels(true);
          }
        } else if (head.kind === 'tech') {
          const tech = EVO_BY_ID[head.id];
          if (!tech || state.techs[tech.id]) {
            state.queue.shift();
            renderQueue();
            return;
          }
          if (isNodeLocked(tech)) {
            state.queue.shift();
            renderQueue();
            return;
          }
          if (isTechAvailable(tech) && canAfford(getNodeCost(tech))) {
            state.queue.shift();
            takeEvoNode(tech.id);
          }
        }
      }

      function adjustGene(channelId, delta) {
        const cur = state.geneAlloc[channelId] || 0;
        if (delta > 0) {
          if (getUsedGenePoints() >= getTotalGenePoints()) return;
          state.geneAlloc[channelId] = cur + 1;
        } else {
          if (cur <= 0) return;
          state.geneAlloc[channelId] = cur - 1;
        }
        AudioFX.tap(delta > 0 ? 560 : 410, 0.045, 'triangle', 0.035);
        renderAllPanels(true);
      }

      function buildSparklinePoints(resId) {
        const arr = historySeries[resId] || [];
        if (arr.length < 2) return '';
        const min = Math.min(...arr);
        const max = Math.max(...arr);
        const span = Math.max(1, max - min);
        const w = 42, h = 12;
        return arr.map((v, idx) => {
          const x = (idx / (arr.length - 1)) * w;
          const y = h - ((v - min) / span) * (h - 2) - 1;
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
      }

      // Persistent Resource Rows: create DOM once per resource, patch text/width in-place!
      function renderResources() {
        const container = document.getElementById('resourceList');
        const caps = getCaps();
        const rates = getRates();
        const evo = getEvoStage();

        for (const r of Object.values(RESOURCES)) {
          let row = document.getElementById(`res-row-${r.id}`);
          if (!state.unlockedRes[r.id]) {
            if (row) row.classList.add('hidden');
            continue;
          }
          const subText = getResourceSub(r.id, evo);
          if (!row) {
            row = document.createElement('div');
            row.id = `res-row-${r.id}`;
            row.setAttribute('data-hover-res', r.id);
            row.className = 'rounded-md bg-white/94 border border-stone-300 px-2.5 py-1.5 shadow-2xs transition cursor-default';
            row.innerHTML = `
              <div class="flex items-center justify-between text-xs gap-1">
                <span class="font-bold truncate" style="color:${r.color}">${r.name} <span id="res-sub-${r.id}" class="text-xs font-normal text-stone-500">${subText}</span></span>
                <div class="flex items-center gap-1.5 shrink-0">
                  <svg width="38" height="12" class="inline-block opacity-75"><polyline id="res-spark-${r.id}" fill="none" stroke="${r.stroke}" stroke-width="1.3" points="" /></svg>
                  <span id="res-rate-${r.id}" class="mono text-xs font-semibold text-stone-400">+0/s</span>
                </div>
              </div>
              <div class="flex items-center justify-between text-xs mono text-stone-700 mt-0.5">
                <span id="res-val-${r.id}">0 / 0</span>
                <span id="res-pct-${r.id}" class="text-xs text-stone-400">0%</span>
              </div>
              <div class="w-full h-1.5 bg-stone-200/90 rounded-full overflow-hidden mt-1">
                <div id="res-bar-${r.id}" class="h-full ${r.bar} transition-all duration-150" style="width:0%"></div>
              </div>
            `;
            container.appendChild(row);
          }
          row.classList.remove('hidden');
          const subEl = document.getElementById(`res-sub-${r.id}`);
          if (subEl && subEl.textContent !== subText) subEl.textContent = subText;

          const val = state.resources[r.id] || 0;
          const cap = caps[r.id];
          const pct = Math.min(100, (val / Math.max(1, cap)) * 100);
          const rate = rates[r.id] || 0;
          const near = pct >= 96;

          row.classList.toggle('cap-near', near);
          const rateEl = document.getElementById(`res-rate-${r.id}`);
          rateEl.textContent = `+${fmt(rate)}/s`;
          rateEl.className = `mono text-xs font-semibold ${rate > 0 ? 'text-teal-800' : 'text-stone-400'}`;

          document.getElementById(`res-val-${r.id}`).innerHTML = `${fmt(val)} <span class="text-stone-400">/ ${fmt(cap)}</span>`;
          const pctEl = document.getElementById(`res-pct-${r.id}`);
          pctEl.textContent = `${Math.floor(pct)}%`;
          pctEl.className = `text-xs ${near ? 'text-amber-700 font-bold' : 'text-stone-400'}`;
          document.getElementById(`res-bar-${r.id}`).style.width = `${pct.toFixed(1)}%`;
          document.getElementById(`res-spark-${r.id}`).setAttribute('points', buildSparklinePoints(r.id));
        }

        // 左上角视窗遭遇状态胶囊：威胁显示红色减产，猎物/分解显示友好绿色/琥珀色机会提示
        const drainBadge = document.getElementById('parasiteDrainBadge');
        if (drainBadge) {
          if (!predator.active) {
            drainBadge.classList.add('hidden');
          } else {
            const enc = getActiveEncounter();
            drainBadge.classList.remove('hidden');
            if (enc.kind === 'threat') {
              drainBadge.className = 'text-xs px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-300 font-bold mono';
              drainBadge.textContent = `${enc.drainLabel || enc.shortName} -${Math.round(getParasiteDrainPct() * 100)}%`;
            } else if (enc.kind === 'decomp') {
              drainBadge.className = 'text-xs px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-900 border border-emerald-300 font-bold';
              drainBadge.textContent = enc.pillLabel || `${enc.shortName} · 点击分解`;
            } else {
              drainBadge.className = 'text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-400 font-bold';
              drainBadge.textContent = enc.pillLabel || `发现${enc.shortName} · 点击捕猎`;
            }
          }
        }

        // 左侧手动按钮标题随阶段/三界自然变化
        const rnaBtnLbl = document.getElementById('btnSynthRnaLabel');
        const dnaBtnLbl = document.getElementById('btnSynthDnaLabel');
        if (rnaBtnLbl && dnaBtnLbl) {
          let rLabel = '采集 RNA', dLabel = '合成 DNA';
          if (evo.rank >= 4) {
            dLabel = '基因演化';
            if (evo.kingdom === 'plant') rLabel = '光合吸收';
            else if (evo.kingdom === 'fungi') rLabel = '分泌分解';
            else rLabel = '觅食采补';
          }
          if (rnaBtnLbl.textContent !== rLabel) rnaBtnLbl.textContent = rLabel;
          if (dnaBtnLbl.textContent !== dLabel) dnaBtnLbl.textContent = dLabel;
        }

        const cMult = getClickBonusMult();
        const rnaClick = evoEffect('click_rna_base') * cMult * pEvoRapidMult();
        document.getElementById('rnaClickHint').textContent = `+${fmt(rnaClick)} / 次`;

        const rnaNeed = getDnaClickCost();
        const dnaClick = getDnaClickGain();
        document.getElementById('dnaClickHint').textContent = `${rnaNeed} → +${fmt(dnaClick)}`;
        document.getElementById('btnSynthDna').classList.toggle('is-disabled', state.resources.rna < rnaNeed || state.resources.dna >= caps.dna);
      }

      function formatInlineCost(costObj) {
        const caps = getCaps();
        return Object.entries(costObj).map(([k, req]) => {
          const cur = state.resources[k] || 0;
          const overCap = req > (caps[k] || 0);
          const ok = cur >= req;
          const cls = overCap ? 'text-rose-700 font-bold underline' : (ok ? 'text-teal-900 font-semibold' : 'text-amber-900');
          return `<span class="inline-block ${cls}">${RESOURCES[k]?.name || k}: ${fmt(req)}</span>`;
        }).join('<span class="text-stone-400 mx-1">·</span>');
      }

      function renderCrisisBanner() {
        const banner = document.getElementById('crisisBanner');
        const headerBadge = document.getElementById('crisisHeaderBadge');
        if (!state.activeCrisis) {
          banner.classList.add('hidden');
          headerBadge.classList.add('hidden');
          headerBadge.classList.remove('inline-flex');
          return;
        }
        const c = getCrisisDef(state.activeCrisis);
        if (!c) return;
        banner.classList.remove('hidden');
        headerBadge.classList.remove('hidden');
        headerBadge.classList.add('inline-flex');
        headerBadge.textContent = c.statusLabel || `⚠ ${c.title}`;

        document.getElementById('crisisTitle').textContent = c.title;
        document.getElementById('crisisPenaltyTag').textContent = c.penaltyDesc;
        document.getElementById('crisisDesc').textContent = c.desc;

        const cost = getCrisisCost(c);
        const costEl = document.getElementById('crisisCostInline');
        if (costEl) {
          if (cost && Object.keys(cost).length) {
            costEl.classList.remove('hidden');
            costEl.innerHTML = `过关消耗：${formatInlineCost(cost)}`;
          } else {
            costEl.classList.add('hidden');
          }
        }

        const btn = document.getElementById('btnResolveCrisis');
        const prereqOk = c.canResolve(state);
        const ready = prereqOk && canAfford(cost);
        btn.disabled = !ready;
        btn.textContent = ready ? '立即适应过关' : (!prereqOk ? '先满足前置' : '资源不足');
      }

      // PERSISTENT-DOM 3-Tier Evolve Grid: 极简高易读卡片（名称 + 标签/等级 + 一行成本），详情全部交由悬停详卡呈现
      function renderEvolveGrid(forceRebuild = false) {
        const sGrid = document.getElementById('gridStructures');
        const evo = getEvoStage();
        const tierInfo = getActiveStructureTier(state, evo);
        const activeTierStructs = STRUCTURES.filter(d => d.eraTier === tierInfo.tier && d.realm === tierInfo.realm);
        const unlockedList = activeTierStructs.filter(d => d.unlocked(state));
        const lockedList = activeTierStructs.filter(d => !d.unlocked(state)).slice(0, 2);

        const secTitle = document.getElementById('structSectionTitle');
        if (secTitle && secTitle.textContent !== tierInfo.title) secTitle.textContent = tierInfo.title;
        document.getElementById('structCountBadge').textContent = `(${unlockedList.length}/${activeTierStructs.length})`;

        const variantTag = `${tierInfo.tier}:${tierInfo.realm}:${isFlytrapRoute(state, evo) ? 'ft' : 'n'}:${state.techs.plant_succulent ? 'c' : ''}${state.techs.plant_kelp ? 'k' : ''}${state.techs.fungi_lichen ? 'l' : ''}`;
        const newStructSig = variantTag + '|' + unlockedList.map(d => d.id).join(',') + '|' + lockedList.map(d => d.id).join(',');
        if (forceRebuild || newStructSig !== structGridSignature) {
          structGridSignature = newStructSig;
          let html = unlockedList.map(def => {
            const disp = getStructureDisplay(def, evo);
            return `
            <button id="card-struct-${def.id}" data-struct="${def.id}" class="evolve-btn sf-compact-card text-left flex flex-col justify-between min-h-[60px]">
              <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="text-sm font-bold text-stone-900 truncate">${disp.name}</span>
                  <span class="text-xs px-1.5 py-0.5 rounded bg-stone-200/90 text-stone-700 font-medium shrink-0">${disp.tag}</span>
                </div>
                <span id="struct-cnt-${def.id}" class="mono text-xs font-bold px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200/80 text-teal-900 shrink-0">0</span>
              </div>
              <div class="text-xs mono mt-1.5 flex items-end justify-between gap-1.5 pointer-events-none">
                <span id="struct-cost-${def.id}" class="leading-snug"></span>
                <span id="struct-pct-${def.id}" class="text-stone-400 shrink-0">0%</span>
              </div>
              <div id="struct-fill-${def.id}" class="evolve-btn-fill" style="width:0%"></div>
            </button>
          `;
          }).join('');

          html += lockedList.map(def => {
            const disp = getStructureDisplay(def, evo);
            return `
            <div data-ghost-struct="${def.id}" class="evolve-ghost-card sf-compact-card flex flex-col justify-between min-h-[60px] select-none cursor-default">
              <div class="flex items-center justify-between gap-1 pointer-events-none">
                <span class="text-sm font-semibold text-stone-600 truncate">🔒 ${disp.name}</span>
                <span class="text-xs px-1.5 py-0.5 rounded bg-stone-200/70 text-stone-500 shrink-0">待演化</span>
              </div>
              <div class="text-xs text-amber-800/90 font-medium mt-1 truncate pointer-events-none">${def.unlockHint}</div>
            </div>
          `;
          }).join('');
          sGrid.innerHTML = html;
        }

        // In-place patch values without replacing button DOM nodes!
        for (const def of unlockedList) {
          const btn = document.getElementById(`card-struct-${def.id}`);
          if (!btn) continue;
          const owned = state.structures[def.id] || 0;
          const bulk = getBulkInfo(def);
          const pct = getCostProgressPct(bulk.cost);
          const capKey = isCapBlocked(bulk.cost);

          btn.classList.toggle('is-disabled', !bulk.affordable);
          document.getElementById(`struct-cnt-${def.id}`).innerHTML = `${owned}${bulk.count > 1 && bulk.affordable ? `<span class="text-amber-700">+${bulk.count}</span>` : ''}`;
          document.getElementById(`struct-cost-${def.id}`).innerHTML = formatInlineCost(bulk.cost);

          const pctEl = document.getElementById(`struct-pct-${def.id}`);
          if (capKey) {
            pctEl.textContent = '需扩上限';
            pctEl.className = 'text-rose-700 font-bold shrink-0';
          } else {
            pctEl.textContent = `${Math.floor(pct)}%`;
            pctEl.className = 'text-stone-400 shrink-0';
          }
          document.getElementById(`struct-fill-${def.id}`).style.width = `${pct.toFixed(0)}%`;
        }

        // 已固化前代基础（可折叠只读明细，产出与上限永久保留）
        const retiredWrap = document.getElementById('retiredStructsWrap');
        if (retiredWrap) {
          const retiredBuilt = STRUCTURES.filter(d => (d.eraTier !== tierInfo.tier || d.realm !== tierInfo.realm) && (state.structures[d.id] || 0) > 0);
          if (!retiredBuilt.length) {
            retiredWrap.classList.add('hidden');
            retiredStructsSig = '';
          } else {
            retiredWrap.classList.remove('hidden');
            const newRetSig = tierInfo.realm + '|' + retiredBuilt.map(d => `${d.id}:${state.structures[d.id]}`).join(',');
            if (forceRebuild || newRetSig !== retiredStructsSig) {
              const prevDetails = document.getElementById('retiredStructsDetails');
              const wasOpen = !!(prevDetails && prevDetails.open);
              retiredStructsSig = newRetSig;
              const byRealm = {};
              let totalLv = 0;
              for (const d of retiredBuilt) {
                const cnt = state.structures[d.id] || 0;
                totalLv += cnt;
                (byRealm[d.realm] = byRealm[d.realm] || []).push({ def: d, cnt });
              }
              const realmSummary = Object.entries(byRealm).map(([rm, arr]) => {
                const rmTitle = (STRUCTURE_REALM_TITLES[rm] && STRUCTURE_REALM_TITLES[rm].title) || rm;
                const lv = arr.reduce((sum, x) => sum + x.cnt, 0);
                return `${rmTitle} ${lv} 级`;
              }).join(' + ');

              const rowsHtml = Object.entries(byRealm).map(([rm, arr]) => {
                const rmTitle = (STRUCTURE_REALM_TITLES[rm] && STRUCTURE_REALM_TITLES[rm].title) || rm;
                const pills = arr.map(({ def, cnt }) => {
                  const dInfo = getStructureDisplay(def, evo);
                  return `<span data-retired-struct="${def.id}" class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-stone-300/90 text-xs text-stone-700 cursor-default"><span class="font-semibold text-stone-800">${dInfo.name}</span><span class="mono text-teal-800 font-bold">Lv.${cnt}</span></span>`;
                }).join('');
                return `
                  <div class="pt-1.5 first:pt-1">
                    <div class="text-xs font-bold text-stone-500 mb-1">${rmTitle}（已固化）</div>
                    <div class="flex flex-wrap gap-1">${pills}</div>
                  </div>
                `;
              }).join('');

              retiredWrap.innerHTML = `
                <details id="retiredStructsDetails" class="rounded-lg bg-stone-100/90 border border-stone-300/90 px-2.5 py-1.5 text-xs text-stone-700" ${wasOpen ? 'open' : ''}>
                  <summary class="cursor-pointer select-none font-semibold text-stone-700 hover:text-teal-800 flex items-center justify-between gap-2">
                    <span class="truncate">已固化前代基础（${realmSummary} · 共 ${totalLv} 级）</span>
                    <span class="text-xs text-stone-500 shrink-0">明细</span>
                  </summary>
                  <div class="mt-1.5 border-t border-stone-200/90 space-y-1">${rowsHtml}</div>
                </details>
              `;
            }
          }
        }

        // Persistent Quick Milestones Grid（精简卡片：名称 + 标签 + 成本，说明交由悬浮详卡）
        const availTechs = EVO_NODES.filter(n => n.kind === 'tech' && isNodeAvailable(n));
        const openForkGroups = Object.values(EVO_GROUPS).filter(g =>
          !getGroupChoice(g.id) && getGroupOptions(g.id).some(n => isNodeAvailable(n))
        );
        const leafSp = getActiveSpeciesDef();
        const showFinaleCard = !!(getEvoStage().finale && !state.speciesFinalized && leafSp);
        const gateCrisis = isCrisisBlockingEvo();

        const qSec = document.getElementById('quickTechSection');
        const qGrid = document.getElementById('gridQuickTechs');
        if (!availTechs.length && !openForkGroups.length && !showFinaleCard && !gateCrisis) {
          qSec.classList.add('hidden');
          quickTechSignature = '';
        } else {
          qSec.classList.remove('hidden');
          const newTechSig = [
            availTechs.map(t => t.id).join(','),
            openForkGroups.map(g => g.id).join(','),
            showFinaleCard ? leafSp.id : '',
            gateCrisis ? gateCrisis.id : ''
          ].join('|');
          if (forceRebuild || newTechSig !== quickTechSignature) {
            quickTechSignature = newTechSig;
            let cardsHtml = availTechs.map(t => `
              <button id="card-qtech-${t.id}" data-quicktech="${t.id}" class="evolve-btn sf-compact-card text-left flex flex-col justify-between min-h-[60px]">
                <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                  <span class="text-sm font-bold text-amber-950 truncate">${t.isLeaf ? '🌟 ' : '★ '}${t.name}</span>
                  <span class="text-xs px-1.5 py-0.5 rounded ${t.isLeaf ? 'bg-teal-700 text-amber-50' : 'bg-amber-200/90 text-amber-950'} font-semibold shrink-0">${t.isLeaf ? '终点物种' : '突破'}</span>
                </div>
                <div class="text-xs mono mt-1.5 flex items-end justify-between gap-1.5 pointer-events-none">
                  <span id="qtech-cost-${t.id}" class="leading-snug"></span>
                  <span id="qtech-pct-${t.id}" class="text-amber-800 font-semibold shrink-0">0%</span>
                </div>
                <div id="qtech-fill-${t.id}" class="evolve-btn-fill" style="width:0%"></div>
              </button>
            `).join('');

            if (openForkGroups.length) {
              const mainFork = openForkGroups.find(g => !g.imprint) || openForkGroups[0];
              cardsHtml += `
                <button data-jump-tab="mutations" class="evolve-btn sf-compact-card is-tech-ready text-left flex flex-col justify-between min-h-[60px]" data-tip-title="⚡ ${mainFork.title}" data-tip-body="有 ${openForkGroups.length} 个进化分岔等待拍板，选定后决定后续演化路线与印记。" data-tip-effect="点击前往「分岔」页">
                  <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                    <span class="text-sm font-bold text-amber-950 truncate">⚡ ${mainFork.title}</span>
                    <span class="text-xs px-1.5 py-0.5 rounded bg-amber-600 text-white font-semibold shrink-0">去选分岔 →</span>
                  </div>
                  <div class="text-xs text-teal-800 font-semibold mt-1.5 pointer-events-none">${openForkGroups.length} 项待选分岔</div>
                </button>
              `;
            }

            if (showFinaleCard) {
              cardsHtml += `
                <button data-jump-tab="species" class="evolve-btn sf-compact-card is-tech-ready text-left flex flex-col justify-between min-h-[60px]" data-tip-title="🌟 已演化为【${leafSp.name}】" data-tip-body="智慧火种已经点亮！前往「种族」页挑选初始落脚地形并举行智慧仪式。" data-tip-effect="点击前往「种族」页">
                  <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                    <span class="text-sm font-bold text-teal-950 truncate">🌟 ${leafSp.name}</span>
                    <span class="text-xs px-1.5 py-0.5 rounded bg-teal-700 text-amber-50 font-semibold shrink-0">举行仪式 →</span>
                  </div>
                  <div class="text-xs text-amber-900 font-semibold mt-1.5 pointer-events-none">智慧已点亮 · 选地形启程</div>
                </button>
              `;
            }

            if (gateCrisis && !availTechs.length) {
              cardsHtml += `
                <div class="rounded-lg bg-rose-50/90 border border-rose-300 sf-compact-card text-left flex flex-col justify-between min-h-[60px]" data-tip-title="⚠ ${gateCrisis.title}" data-tip-body="${gateCrisis.desc}" data-tip-effect="需先在上方红条适应过关才能继续演化">
                  <div class="text-sm font-bold text-rose-900 truncate">⚠ ${gateCrisis.title}</div>
                  <div class="text-xs text-rose-800 mt-1">需先适应上方危机过关</div>
                </div>
              `;
            }

            qGrid.innerHTML = cardsHtml;
          }

          for (const t of availTechs) {
            const btn = document.getElementById(`card-qtech-${t.id}`);
            if (!btn) continue;
            const cost = getNodeCost(t);
            const ok = canAfford(cost);
            const pct = getCostProgressPct(cost);
            btn.classList.toggle('is-tech-ready', ok);
            btn.classList.toggle('is-disabled', !ok);
            document.getElementById(`qtech-cost-${t.id}`).innerHTML = formatInlineCost(cost);
            document.getElementById(`qtech-pct-${t.id}`).textContent = `${Math.floor(pct)}%`;
            document.getElementById(`qtech-fill-${t.id}`).style.width = `${pct.toFixed(0)}%`;
          }
        }
      }

      function getGroupOptions(groupId) {
        return EVO_NODES.filter(n => n.group === groupId);
      }

      // 当前路线上还可能遇到（或已经选过）的分岔组（过滤掉已经互斥锁死的支线分岔组）
      function getRelevantGroups(s = state) {
        return Object.values(EVO_GROUPS).filter((g) => {
          if (getGroupChoice(g.id, s)) return true;
          return getGroupOptions(g.id).some(n => !isNodeLocked(n, s));
        });
      }

      // 兼容旧名称
      function getVisibleGroups() {
        return getRelevantGroups(state);
      }

      // 组是否已开放：任何一个选项的前置满足（忽略危机门控以便展示卡片）或已经选过
      function isGroupOpen(groupId) {
        return getGroupOptions(groupId).some(n => state.techs[n.id] || isNodeAvailable(n, state, true));
      }

      let lastMutPanelSig = '';
      function renderMutationsPanel(onlyBadges = false) {
        const groups = getRelevantGroups();
        const chosenGroups = groups.filter(g => !!getGroupChoice(g.id));
        const openGroups = groups.filter(g => !getGroupChoice(g.id) && isGroupOpen(g.id));
        const futureGroups = groups.filter(g => !getGroupChoice(g.id) && !isGroupOpen(g.id));

        let readyTiers = 0;
        for (const g of openGroups) {
          if (getGroupOptions(g.id).some(n => isNodeAvailable(n) && canAfford(getNodeCost(n)))) readyTiers++;
        }

        const badge = document.getElementById('mutBadge');
        badge.textContent = readyTiers > 0 ? '可选!' : (openGroups.length > 0 ? `待选 ${openGroups.length}` : `${chosenGroups.length}`);
        badge.className = readyTiers > 0
          ? 'ml-1 px-1.5 py-0.5 rounded-full bg-amber-600 text-white text-xs mono font-bold'
          : (openGroups.length > 0
            ? 'ml-1 px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 text-xs mono font-semibold'
            : 'ml-1 px-1.5 py-0.5 rounded-full bg-stone-200 text-stone-700 text-xs mono');

        document.getElementById('mutHeaderProgress').textContent = openGroups.length > 0
          ? `已选 ${chosenGroups.length} 项 · ${openGroups.length} 项待选`
          : `已选 ${chosenGroups.length} 项`;
        if (onlyBadges) return;

        const gateCrisis = isCrisisBlockingEvo();
        const sig = [
          gateCrisis ? gateCrisis.id : '',
          openGroups.map(g => g.id + ':' + getGroupOptions(g.id).map(o => (isNodeAvailable(o) && canAfford(getNodeCost(o)) ? '1' : '0') + (isNodeLocked(o) ? 'L' : '')).join('')).join('|'),
          chosenGroups.map(g => g.id + '=' + getGroupChoice(g.id)).join('|'),
          futureGroups.map(g => g.id).join(',')
        ].join('||');
        if (sig === lastMutPanelSig) return;
        lastMutPanelSig = sig;
        const renderGroupCard = (tier) => {
          const picked = getGroupChoice(tier.id);
          const opts = getGroupOptions(tier.id);
          const sameCost = opts.every(o => JSON.stringify(getNodeCost(o)) === JSON.stringify(getNodeCost(opts[0])));
          const cols = opts.length >= 3 ? 'sm:grid-cols-3' : 'sm:grid-cols-2';
          const tagHtml = tier.imprint
            ? '<span class="text-xs px-1.5 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200 font-semibold">进化印记</span>'
            : (tier.final
              ? '<span class="text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 font-semibold">决定种族</span>'
              : (tier.big ? '<span class="text-xs px-1.5 py-0.5 rounded bg-amber-600 text-white font-semibold">主线分岔</span>' : ''));
          return `
            <div class="rounded-lg bg-white border ${!picked && (tier.big || tier.final) ? 'border-amber-500 ring-1 ring-amber-400/35' : (picked ? 'border-teal-300' : 'border-stone-300')} px-2.5 py-2 shadow-2xs">
              <div class="flex flex-wrap items-center justify-between gap-1.5 mb-1.5">
                <div class="flex items-center gap-1.5">
                  <span class="text-sm font-bold text-stone-900">${tier.title}</span>
                  ${tagHtml}
                </div>
                <span class="text-xs mono">${picked ? '<span class="text-teal-800 font-bold">✓ 已定型</span>' : (sameCost ? `${formatInlineCost(getNodeCost(opts[0]))}` : '')}</span>
              </div>
              ${!picked && gateCrisis ? `<div class="text-xs text-rose-700 font-semibold mb-1.5">⚠ 需先解除「${gateCrisis.title}」</div>` : ''}
              <div class="grid grid-cols-1 ${cols} gap-1.5">
                ${opts.map(opt => {
                  const isChosen = picked === opt.id;
                  const isLockedOut = !isChosen && isNodeLocked(opt);
                  const optCost = getNodeCost(opt);
                  const affordable = !picked && isNodeAvailable(opt) && canAfford(optCost);
                  const leafSp = opt.isLeaf && opt.species ? getSpeciesDef(opt.species) : null;
                  const isDisabled = !!(picked || !affordable);
                  return `
                    <button type="button" data-mut-tier="${tier.id}" data-mut-opt="${opt.id}" aria-disabled="${isDisabled ? 'true' : 'false'}" class="sf-compact-card text-left rounded-lg border transition flex flex-col justify-between gap-1 ${
                      isChosen
                        ? 'bg-teal-50/90 border-teal-600 ring-1 ring-teal-500/40 cursor-default'
                        : (isLockedOut ? 'bg-stone-100 border-stone-200 opacity-50 cursor-not-allowed' : (affordable ? 'bg-amber-50/75 border-amber-400 hover:border-teal-600 cursor-pointer shadow-2xs' : 'bg-stone-50 border-stone-200 opacity-80 cursor-not-allowed'))
                    }">
                      <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                        <span class="text-sm font-bold text-stone-900 truncate">${leafSp ? '🌟 ' : ''}${opt.name}</span>
                        <span class="text-xs font-bold shrink-0 ${isChosen ? 'text-teal-800' : (isLockedOut ? 'text-stone-400' : (affordable ? 'text-amber-800' : 'text-stone-500'))}">${isChosen ? '✓ 已选' : (isLockedOut ? '互斥' : (affordable ? '可选' : '不足'))}</span>
                      </div>
                      ${!sameCost && !picked ? `<div class="text-xs mono pointer-events-none">${formatInlineCost(optCost)}</div>` : ''}
                    </button>
                  `;
                }).join('')}
              </div>
            </div>
          `;
        };

        const box = document.getElementById('mutationTiersList');
        const sections = [];
        if (openGroups.length) {
          sections.push(`
            <div class="space-y-1.5">
              <div class="text-xs font-bold text-amber-900 px-0.5">⚡ 当前开放分岔</div>
              ${openGroups.map(renderGroupCard).join('')}
            </div>
          `);
        }
        if (chosenGroups.length) {
          sections.push(`
            <div class="space-y-1.5">
              <div class="text-xs font-bold text-teal-900 px-0.5">✓ 已定型分岔与印记（${chosenGroups.length} 项）</div>
              ${chosenGroups.map(renderGroupCard).join('')}
            </div>
          `);
        }
        if (futureGroups.length) {
          const previewFuture = futureGroups.slice(0, 3);
          sections.push(`
            <div class="space-y-1">
              <div class="text-xs font-bold text-stone-500 px-0.5">🔒 后续分岔（共 ${futureGroups.length} 个）</div>
              ${previewFuture.map(tier => {
                const firstOpt = getGroupOptions(tier.id)[0];
                const prereqText = tier.hint || (firstOpt ? getMissingPrereqText(firstOpt) : '继续推进当前路线解锁');
                return `
                  <div class="evolve-ghost-card px-2.5 py-2 flex items-center justify-between gap-2">
                    <div class="min-w-0">
                      <div class="text-sm font-bold text-stone-600">🔒 ${tier.title}</div>
                      <div class="text-xs text-stone-500 mt-0.5 truncate">${prereqText}</div>
                    </div>
                    <span class="text-xs mono px-2 py-0.5 rounded bg-stone-200 text-stone-500 shrink-0">待解锁</span>
                  </div>
                `;
              }).join('')}
            </div>
          `);
        }
        box.innerHTML = sections.join('') || '<div class="text-xs text-stone-500 text-center py-4">所有分岔均已定型。</div>';
      }

      function renderGenePanel(onlyBadge = false) {
        const unlocked = !!state.techs.rna_translation;
        const badge = document.getElementById('freeGeneBadge');

        if (!unlocked) {
          badge.textContent = '待解锁';
          badge.className = 'ml-1 px-1.5 py-0.5 rounded-full bg-stone-200 text-stone-500 text-xs mono';
          if (!onlyBadge) {
            document.getElementById('dnaLockedBanner').classList.remove('hidden');
            document.getElementById('dnaActiveContent').classList.add('hidden');
          }
          return;
        }

        const total = getTotalGenePoints();
        const used = getUsedGenePoints();
        const avail = Math.max(0, total - used);

        badge.textContent = avail > 0 ? `+${avail}` : `${total}`;
        badge.className = avail > 0
          ? 'ml-1 px-1.5 py-0.5 rounded-full bg-teal-700 text-amber-50 text-xs mono font-bold'
          : 'ml-1 px-1.5 py-0.5 rounded-full bg-stone-200 text-stone-700 text-xs mono';

        if (onlyBadge) return;

        document.getElementById('dnaLockedBanner').classList.add('hidden');
        document.getElementById('dnaActiveContent').classList.remove('hidden');
        document.getElementById('genePointsAvail').textContent = avail;
        document.getElementById('genePointsTotal').textContent = total;

        const hintBadge = document.getElementById('genePanelHintBadge');
        if (hintBadge) {
          const evo = getEvoStage();
          const tierInfo = getActiveStructureTier(state, evo);
          let tipBody = '每个「核糖体」和「细胞核」提供 1 点，随时可免费加减重置。';
          if (tierInfo.tier > 1) {
            const sources = STRUCTURES
              .filter(d => d.eraTier === tierInfo.tier && d.realm === tierInfo.realm && (d.genePts || 0) > 0)
              .map(d => `「${getStructureDisplay(d, evo).name}」(+${d.genePts}点/级)`);
            const srcText = sources.length ? `升级${sources.join('、')}可获得新基因点；` : '';
            tipBody = `${srcText}前代已固化的基因点永久保留，随时可免费调整分配。`;
          }
          hintBadge.setAttribute('data-tip-body', tipBody);
        }

        const list = document.getElementById('geneChannelsList');
        list.innerHTML = GENE_CHANNELS.map(ch => {
          const pts = state.geneAlloc[ch.id] || 0;
          return `
            <div data-gene-channel="${ch.id}" class="sf-compact-card rounded-lg bg-white border border-stone-300 flex flex-col justify-between gap-2 shadow-2xs cursor-default">
              <div class="flex items-center justify-between gap-1.5 pointer-events-none">
                <span class="text-sm font-bold ${ch.color}">${ch.name}</span>
                <span class="mono text-xs font-bold px-2 py-0.5 rounded border ${ch.badgeBg}">${pts} 点</span>
              </div>
              <div class="flex items-center gap-1.5">
                <button type="button" data-gene-dec="${ch.id}" class="flex-1 py-1 rounded border border-stone-300 bg-stone-100 hover:bg-stone-200 text-xs font-bold text-stone-700 disabled:opacity-40" ${pts <= 0 ? 'disabled' : ''}>- 减少</button>
                <button type="button" data-gene-inc="${ch.id}" class="flex-1 py-1 rounded border border-teal-700 bg-teal-700 hover:bg-teal-800 text-xs font-bold text-white disabled:opacity-40" ${avail <= 0 ? 'disabled' : ''}>+ 增加</button>
              </div>
            </div>
          `;
        }).join('');
      }

      // 按物种习性推荐初始落脚地形（仍允许玩家自选任意地形）
      function getRecommendedHabitat(sp) {
        if (!sp) return 'valley';
        if (sp.move === 'swim' || sp.move === 'sessile_water' || sp.genusId === 'aquatic_symbiotic') return 'coastal';
        if (sp.id === 'cactoid') return 'desert';
        if (sp.id === 'homo_borealis' || sp.id === 'lichenoid') return 'taiga';
        if (sp.id === 'lupine' || sp.id === 'felid') return 'savanna';
        if (sp.id === 'gecko') return 'highland';
        return 'valley';
      }

      // 物种卡片图标：优先精灵图，缺图时回退 heroSprite，再缺时画简洁文字徽章（避免空 src 破图）
      const KINGDOM_EMBLEM_CLS = {
        animal: 'bg-teal-100 text-teal-900 border-teal-300',
        plant:  'bg-emerald-100 text-emerald-900 border-emerald-300',
        fungi:  'bg-amber-100 text-amber-900 border-amber-300'
      };
      function renderSpeciesIconHtml(sp, sizeCls = 'w-9 h-9') {
        const uri = (sp && SPRITE_URIS[sp.id]) || (sp && sp.heroSprite && SPRITE_URIS[sp.heroSprite]) || '';
        if (uri) {
          return `<img src="${withAssetVer(uri)}" alt="${sp.name}" class="${sizeCls} object-contain shrink-0 pixel-art-img rounded bg-amber-50/70 border border-stone-200/80 p-0.5" />`;
        }
        const g = sp && getGenusDef(sp.genusId);
        const k = (g && g.kingdom) || 'animal';
        const cls = KINGDOM_EMBLEM_CLS[k] || KINGDOM_EMBLEM_CLS.animal;
        const ch = (sp && sp.name ? sp.name.slice(0, 1) : '？');
        const txtSize = sizeCls.includes('w-12') ? 'text-base' : 'text-xs';
        return `<div class="${sizeCls} species-emblem shrink-0 rounded border ${cls} ${txtSize}">${ch}</div>`;
      }

      // 进化树可见节点：all = 全部三界 23 族（含已锁死分支）；active = 仅当前可达与已走路线
      function getTreeNodes(mode = state.treeMode || 'all') {
        if (mode === 'active') {
          return EVO_NODES.filter(n => state.techs[n.id] || !isNodeLocked(n));
        }
        return EVO_NODES;
      }

      // 自动排布整棵 3 界分叉树（左→右按深度分列，纵向上 23 族叶子互不重叠）
      let lastTreeLayout = null;
      let treeSvgSignature = '';
      function computeTreeLayout(mode = state.treeMode || 'all') {
        const visible = getTreeNodes(mode);
        const visMap = {};
        visible.forEach(n => { visMap[n.id] = n; });

        const colMap = {};
        const getCol = (id) => {
          if (colMap[id] != null) return colMap[id];
          const n = EVO_BY_ID[id];
          if (!n || !(n.prereqs || []).length) return (colMap[id] = 0);
          return (colMap[id] = 1 + Math.max(...n.prereqs.map(getCol)));
        };
        visible.forEach(n => getCol(n.id));

        // 构造三界子树（以 kingdom_animal / kingdom_plant / kingdom_fungi 为根）
        const treeKids = {};
        const KINGDOM_ROOTS = ['kingdom_animal', 'kingdom_plant', 'kingdom_fungi'];
        const isKingdomSubtree = (n) => !!(n.kingdom || n.setsKingdom);
        visible.forEach((n) => {
          if (!n.kingdom) return; // 细胞时代与三个界根节点不挂父边到子树表
          const p = (n.prereqs || []).find(pid => KINGDOM_ROOTS.includes(pid))
            || (n.prereqs || []).find(pid => visMap[pid] && isKingdomSubtree(visMap[pid]))
            || (n.prereqs || [])[0];
          if (p && visMap[p]) {
            (treeKids[p] = treeKids[p] || []).push(n.id);
          }
        });

        const rowMap = {};
        const lanes = [];
        let nextRow = 3.2;
        const layoutSubtree = (id) => {
          const kids = treeKids[id] || [];
          if (!kids.length) {
            rowMap[id] = nextRow;
            nextRow += 1.0;
            return { min: rowMap[id], max: rowMap[id] };
          }
          let minR = Infinity, maxR = -Infinity;
          const childRows = [];
          for (const cid of kids) {
            const b = layoutSubtree(cid);
            minR = Math.min(minR, b.min);
            maxR = Math.max(maxR, b.max);
            childRows.push(rowMap[cid]);
          }
          rowMap[id] = (childRows[0] + childRows[childRows.length - 1]) / 2;
          return { min: minR, max: maxR };
        };

        const kMeta = {
          kingdom_animal: { label: '动物界 · 16 族', fill: 'rgba(20, 184, 166, 0.055)', stroke: '#99f6e4', text: '#0f766e' },
          kingdom_plant:  { label: '植物界 · 4 族',  fill: 'rgba(34, 197, 94, 0.06)',   stroke: '#bbf7d0', text: '#15803d' },
          kingdom_fungi:  { label: '真菌界 · 3 族',  fill: 'rgba(217, 119, 6, 0.06)',   stroke: '#fde68a', text: '#b45309' }
        };
        let firstKRow = null;
        KINGDOM_ROOTS.forEach((kr) => {
          if (!visMap[kr]) return;
          const bounds = layoutSubtree(kr);
          if (firstKRow == null) firstKRow = rowMap[kr];
          lanes.push(Object.assign({ id: kr, minRow: bounds.min, maxRow: bounds.max }, kMeta[kr]));
          nextRow += 0.65;
        });

        // 细胞时代（列 0–4）与早期的两个印记分岔
        const baseY = Math.max(3.8, Math.min(8.5, firstKRow != null ? firstKRow : 4.5));
        const fixedRows = {
          fluid_membrane: 0.45,
          silicate_wall: 1.45,
          chemosynthesis: 0.45,
          heterotrophy: 1.45,
          aerobic_respiration: 1.55,
          lipid_vesicle: baseY,
          rna_translation: baseY - 0.85,
          nucleic_replication: baseY + 0.85,
          innate_immunity: baseY - 0.85,
          motility: baseY + 0.85,
          eukaryote: baseY
        };
        Object.entries(fixedRows).forEach(([id, r]) => {
          if (visMap[id] && rowMap[id] == null) rowMap[id] = r;
        });
        visible.forEach((n) => {
          if (rowMap[n.id] == null) {
            rowMap[n.id] = nextRow;
            nextRow += 1.0;
          }
        });

        const COL_STEP = 114;
        const ROW_STEP = 35;
        const PAD_X = 68;
        const PAD_Y = 28;
        let maxCol = 0, maxRow = 0;
        const pos = {};
        visible.forEach((n) => {
          const c = colMap[n.id] || 0;
          const r = rowMap[n.id] || 0;
          if (c > maxCol) maxCol = c;
          if (r > maxRow) maxRow = r;
          const w = n.isLeaf ? 104 : 92;
          const h = 25;
          pos[n.id] = { x: Math.round(PAD_X + c * COL_STEP), y: Math.round(PAD_Y + r * ROW_STEP), w, h, col: c, row: r };
        });

        const width = Math.max(660, Math.round(PAD_X * 2 + maxCol * COL_STEP + 60));
        const height = Math.max(220, Math.round(PAD_Y * 2 + maxRow * ROW_STEP + 26));
        return { visible, visMap, pos, lanes, width, height, ROW_STEP, PAD_Y };
      }

      function focusTreeNode(nodeId) {
        const vp = document.getElementById('treeViewport');
        if (!vp || !lastTreeLayout || !lastTreeLayout.pos[nodeId]) return;
        const p = lastTreeLayout.pos[nodeId];
        vp.scrollTo({
          left: Math.max(0, p.x - vp.clientWidth * 0.45),
          top: Math.max(0, p.y - vp.clientHeight * 0.48),
          behavior: 'smooth'
        });
      }

      function focusTreeCurrentNode() {
        const target = EVO_NODES.find(n => isNodeAvailable(n))
          || EVO_BY_ID[getEvoPath().slice(-1)[0]]
          || EVO_BY_ID.lipid_vesicle;
        if (target) {
          state.selectedTechId = target.id;
          renderTechTree(false);
          focusTreeNode(target.id);
        }
      }

      function renderTechTree(onlyBadge = false) {
        const readyCount = EVO_NODES.filter(n => isNodeAvailable(n) && canAfford(getNodeCost(n))).length;
        const badge = document.getElementById('techBadge');
        badge.classList.toggle('hidden', readyCount === 0);
        if (readyCount > 0) badge.textContent = readyCount;
        if (onlyBadge) return;

        const mode = state.treeMode || 'all';
        document.querySelectorAll('.tree-mode-btn').forEach((b) => {
          const on = b.getAttribute('data-tree-mode') === mode;
          b.className = 'tree-mode-btn px-2 py-0.5 rounded border transition ' + (
            on ? 'bg-teal-700 text-amber-50 border-teal-800 font-semibold' : 'bg-white hover:bg-amber-50 text-stone-700 border-stone-300'
          );
        });

        const layout = computeTreeLayout(mode);
        lastTreeLayout = layout;
        const { visible, visMap, pos, lanes, width, height, ROW_STEP, PAD_Y } = layout;

        // 选中节点回退：当前选中不在视图里时，自动指到第一个可演化节点
        let sel = (state.selectedTechId && visMap[state.selectedTechId]) ? visMap[state.selectedTechId] : null;
        if (!sel) {
          sel = visible.find(n => isNodeAvailable(n)) || visible[0];
          if (sel) state.selectedTechId = sel.id;
        }

        // 仅在状态快照变化时重绘 SVG，避免 150ms 刷新打断拖拽与点击
        const sig = [
          mode,
          sel ? sel.id : '',
          state.activeCrisis || '',
          visible.map(n => (state.techs[n.id] ? '1' : (isNodeLocked(n) ? 'X' : (isNodeAvailable(n) ? (canAfford(getNodeCost(n)) ? 'R' : 'A') : '0')))).join('')
        ].join('|');

        const svg = document.getElementById('techTreeSvg');
        if (sig !== treeSvgSignature) {
          treeSvgSignature = sig;
          svg.setAttribute('width', width);
          svg.setAttribute('height', height);
          svg.setAttribute('viewBox', `0 0 ${width} ${height}`);

          let bgLanes = '';
          // 印记区轻底色
          bgLanes += `<rect x="115" y="6" width="232" height="72" rx="6" fill="rgba(217, 119, 6, 0.05)" stroke="#e7d7b9" stroke-dasharray="3 3" />`;
          bgLanes += `<text x="122" y="17" fill="#92400e" font-size="9" font-weight="700">早期进化印记（带入石器时代）</text>`;

          for (const ln of lanes) {
            const y0 = Math.round(PAD_Y + ln.minRow * ROW_STEP - 17);
            const y1 = Math.round(PAD_Y + ln.maxRow * ROW_STEP + 17);
            bgLanes += `<rect x="462" y="${y0}" width="${width - 472}" height="${Math.max(28, y1 - y0)}" rx="7" fill="${ln.fill}" stroke="${ln.stroke}" stroke-width="1" />`;
            bgLanes += `<text x="470" y="${y0 + 12}" fill="${ln.text}" font-size="9.5" font-weight="700" opacity="0.85">${ln.label}</text>`;
          }

          let edges = '';
          for (const t of visible) {
            const tp = pos[t.id];
            const tDone = !!state.techs[t.id];
            const tLocked = isNodeLocked(t);
            for (const pId of (t.prereqs || [])) {
              const p = visMap[pId];
              if (!p) continue;
              const pp = pos[p.id];
              const pDone = !!state.techs[p.id];
              const both = pDone && tDone;
              const active = pDone && !tDone && !tLocked;
              const secondaryAerobic = p.id === 'aerobic_respiration' && t.kingdom;
              const stroke = both ? '#0f766e' : (tLocked ? '#cbc2b3' : (active ? '#d97706' : '#cfc2ab'));
              const sw = both ? 2.4 : (active ? 1.9 : 1.25);
              const op = tLocked ? 0.35 : (secondaryAerobic && !both ? 0.42 : 0.92);
              const x1 = pp.x + pp.w * 0.5;
              const y1 = pp.y;
              const x2 = tp.x - tp.w * 0.5;
              const y2 = tp.y;
              const mx = Math.round((x1 + x2) * 0.5);
              edges += `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-opacity="${op}" ${tLocked ? 'stroke-dasharray="3 3"' : ''} class="${active ? 'flow-line' : ''}" />`;
            }
          }

          let nodes = '';
          for (const t of visible) {
            const p = pos[t.id];
            const done = !!state.techs[t.id];
            const locked = isNodeLocked(t);
            const avail = isNodeAvailable(t);
            const ok = avail && canAfford(getNodeCost(t));
            const isSel = sel && sel.id === t.id;
            const isFork = t.kind === 'fork';
            const isLeaf = !!t.isLeaf;

            let fill = '#faf5e8', stroke = '#c4b59d', txt = '#6b5c49';
            if (done) { fill = '#ccfbf1'; stroke = '#0f766e'; txt = '#115e59'; }
            else if (locked) { fill = '#e7e2d8'; stroke = '#a8a29e'; txt = '#78716c'; }
            else if (ok) { fill = '#fef3c7'; stroke = '#d97706'; txt = '#92400e'; }
            else if (avail) { fill = '#ffffff'; stroke = '#57534e'; txt = '#1c1917'; }
            if (isLeaf && !done && !locked && !ok) { fill = '#fffbeb'; stroke = '#b45309'; txt = '#78350f'; }

            const x0 = Math.round(p.x - p.w * 0.5);
            const y0 = Math.round(p.y - p.h * 0.5);
            const rawLbl = isLeaf && t.species && getSpeciesDef(t.species)
              ? getSpeciesDef(t.species).name
              : (t.short || t.name);
            const lbl = rawLbl.length > 6 ? rawLbl.slice(0, 6) + '…' : rawLbl;
            const prefix = done ? '✓ ' : (locked ? '✕ ' : (isLeaf ? '★ ' : ''));

            nodes += `
              <g data-tech="${t.id}" class="tree-node${locked ? ' is-locked' : ''}">
                ${isSel ? `<rect x="${x0 - 3}" y="${y0 - 3}" width="${p.w + 6}" height="${p.h + 6}" rx="7" fill="none" stroke="#0f766e" stroke-width="2" stroke-dasharray="4 2" />` : ''}
                <rect x="${x0}" y="${y0}" width="${p.w}" height="${p.h}" rx="${isLeaf ? 12 : 5}" fill="${fill}" stroke="${stroke}" stroke-width="${isLeaf || ok || done ? 1.8 : 1.2}" ${locked ? 'stroke-dasharray="3 2"' : ''} />
                ${isFork && !isLeaf ? `<rect x="${x0 + 1}" y="${y0 + 3}" width="3" height="${p.h - 6}" rx="1.5" fill="${done ? '#0f766e' : (locked ? '#a8a29e' : '#d97706')}" />` : ''}
                <text x="${p.x + (isFork && !isLeaf ? 2 : 0)}" y="${p.y + 3.8}" text-anchor="middle" fill="${txt}" font-size="${isLeaf ? 10 : 9.8}" font-weight="${done || ok || isLeaf ? 700 : 600}">${prefix}${lbl}</text>
                ${t.crisis ? `<circle cx="${x0 + p.w - 3}" cy="${y0 + 2}" r="4.5" fill="${state.resolvedCrises[t.crisis] ? '#0f766e' : '#be123c'}" /><text x="${x0 + p.w - 3}" y="${y0 + 4.8}" text-anchor="middle" fill="#fff" font-size="6.5" font-weight="900">${state.resolvedCrises[t.crisis] ? '✓' : '!'}</text>` : ''}
              </g>
            `;
          }
          svg.innerHTML = bgLanes + edges + nodes;
        }

        // 更新右侧节点详情面板（始终刷新成本进度与按钮状态）
        if (sel) {
          const done = !!state.techs[sel.id];
          const locked = isNodeLocked(sel);
          const avail = isNodeAvailable(sel);
          const gateCrisis = isCrisisBlockingEvo();
          const selCost = getNodeCost(sel);
          const ok = avail && canAfford(selCost);
          const sp = sel.isLeaf && sel.species ? getSpeciesDef(sel.species) : null;
          const g = sel.group && EVO_GROUPS[sel.group];
          const cDef = sel.crisis && getCrisisDef(sel.crisis);

          const badges = [];
          if (sel.isLeaf) badges.push('<span class="px-1.5 py-0.2 rounded bg-amber-100 text-amber-900 border border-amber-300 font-bold">★ 终点物种</span>');
          else if (sel.kind === 'fork') badges.push(`<span class="px-1.5 py-0.2 rounded bg-amber-50 text-amber-900 border border-amber-300 font-semibold">互斥分岔${g && g.imprint ? ' · 印记' : ''}</span>`);
          else badges.push('<span class="px-1.5 py-0.2 rounded bg-stone-100 text-stone-700 border border-stone-300 font-semibold">进化节点</span>');
          if (typeof sel.ageMa === 'number') badges.push(`<span class="mono px-1.5 py-0.2 rounded bg-teal-50 text-teal-800 border border-teal-200">${formatAgeMa(sel.ageMa)}</span>`);
          if (done) badges.push('<span class="px-1.5 py-0.2 rounded bg-teal-700 text-white font-bold">✓ 已完成</span>');
          else if (locked) badges.push('<span class="px-1.5 py-0.2 rounded bg-stone-200 text-stone-600 font-bold">✕ 已锁死</span>');
          else if (ok) badges.push('<span class="px-1.5 py-0.2 rounded bg-amber-600 text-white font-bold">可立即演化</span>');
          document.getElementById('inspBadgeRow').innerHTML = badges.join('');

          document.getElementById('inspTitle').textContent = sel.name;
          document.getElementById('inspDesc').textContent = sel.desc;

          const pcBox = document.getElementById('inspProsCons');
          const pcLines = [];
          if (sel.pros) pcLines.push(`<div class="text-teal-800 font-semibold">长处：${sel.pros}</div>`);
          if (sel.cons) pcLines.push(`<div class="text-rose-700">短处：${sel.cons}</div>`);
          if (!sel.pros && sel.effectDesc) pcLines.push(`<div class="text-teal-800 font-semibold">效果：${sel.effectDesc}</div>`);
          if (cDef) {
            const cDone = !!state.resolvedCrises[sel.crisis];
            pcLines.push(`<div class="${cDone ? 'text-teal-700' : 'text-rose-700 font-semibold'}">${cDone ? '✓ 已渡过危机' : '⚠ 触发危机'}：${cDef.title}</div>`);
          }
          if (sp) {
            const sg = getGenusDef(sp.genusId) || NO_GENUS;
            pcLines.push(`<div class="rounded bg-amber-50 border border-amber-200 px-1.5 py-1 text-amber-950">定型物种：<strong>${sp.name}</strong>（${sg.name} · ${sp.clade}）</div>`);
          }
          if (pcLines.length) {
            pcBox.classList.remove('hidden');
            pcBox.innerHTML = pcLines.join('');
          } else {
            pcBox.classList.add('hidden');
          }

          const lockBox = document.getElementById('inspLockReason');
          if (locked) {
            lockBox.classList.remove('hidden');
            lockBox.textContent = `🔒 ${getNodeLockReason(sel)}`;
          } else if (!done && gateCrisis && isNodeAvailable(sel, state, true)) {
            lockBox.classList.remove('hidden');
            lockBox.textContent = `⚠ 正在经历「${gateCrisis.title}」，需先过关才能继续演化。`;
          } else {
            lockBox.classList.add('hidden');
          }

          const costEl = document.getElementById('inspCost');
          if (done) {
            costEl.innerHTML = '<span class="text-teal-800 font-semibold">✓ 已完成此阶段</span>';
          } else if (locked) {
            costEl.innerHTML = '<span class="text-stone-500">此路线已因前置分岔封闭</span>';
          } else {
            costEl.innerHTML = `消耗：${formatInlineCost(selCost)}` + (!avail && !gateCrisis ? `<div class="text-amber-800 mt-0.5">${getMissingPrereqText(sel)}</div>` : '');
          }

          const btn = document.getElementById('btnResearchSelected');
          btn.disabled = !ok;
          btn.textContent = done ? '已完成'
            : (locked ? '路线已锁死'
              : (gateCrisis && isNodeAvailable(sel, state, true) ? '需先渡过危机'
                : (ok ? (sel.kind === 'fork' ? '选择此路线' : '立即研究') : (avail ? '资源不足' : '前置未满'))));
        }
      }

      // 还差哪些前置
      function getMissingPrereqText(n) {
        const miss = (n.prereqs || []).filter(p => !state.techs[p]).map(p => EVO_BY_ID[p]).filter(Boolean);
        if (!miss.length) return '需先点前置项';
        return '还需：' + miss.map(m => m.kind === 'fork' ? `在「分岔」页选「${m.name}」` : `「${m.name}」`).join('、');
      }

      // 构建导出给石器时代的完整第 0 时代结果对象
      function buildEra0Result(s = state) {
        const spId = getLeafSpeciesId(s);
        if (!spId) return null;
        const sp = getSpeciesDef(spId);
        if (!sp) return null;
        const genus = getGenusDef(sp.genusId) || NO_GENUS;
        const hab = HABITAT_OPTIONS.find(h => h.id === (s.selectedHabitatId || getRecommendedHabitat(sp))) || HABITAT_OPTIONS[0];
        const imprints = getImprints(s).map(x => ({
          id: x.node.id,
          groupId: x.group.id,
          groupTitle: x.group.title,
          name: x.node.name,
          effectDesc: x.node.effectDesc || x.node.desc,
          earlyImprint: !!x.group.imprint
        }));
        const crisesSurvived = Object.keys(s.resolvedCrises || {}).filter(cid => s.resolvedCrises[cid]);
        return {
          speciesId: sp.id,
          speciesName: sp.name,
          genusId: genus.id,
          genusName: genus.name,
          kingdom: getKingdom(s) || genus.kingdom || 'animal',
          path: getEvoPath(s),
          imprints,
          habitat: hab.id,
          habitatName: hab.name,
          habitatBiome: hab.evolveBiome,
          crisesSurvived,
          ageMa: Number((s.ageMa || 0).toFixed(2)),
          sharedTrait: genus.sharedTrait,
          posTraits: sp.posTraits,
          negTrait: sp.negTrait
        };
      }

      function computeFinalizedSpec() {
        const res = buildEra0Result(state);
        if (!res) return null;
        const sp = getSpeciesDef(res.speciesId);
        const genus = getGenusDef(res.genusId) || NO_GENUS;
        const hab = HABITAT_OPTIONS.find(h => h.id === res.habitat) || HABITAT_OPTIONS[0];
        return {
          speciesId: sp.id,
          genusId: genus.id,
          genusName: genus.name,
          kingdom: res.kingdom,
          clade: sp.clade,
          habitatId: hab.id,
          habitatName: hab.name,
          name: `${sp.name} · ${hab.name}`,
          imprints: res.imprints,
          traits: [
            { name: genus.sharedTrait.name, desc: genus.sharedTrait.desc },
            ...sp.posTraits.map(t => ({ name: `+${t.name}`, desc: t.desc })),
            { name: `-${sp.negTrait.name}`, desc: sp.negTrait.desc },
            { name: hab.name, desc: hab.desc }
          ]
        };
      }

      function renderSpeciesPanel() {
        const curFilter = state.selectedGenusFilter || 'all';
        const leafSpId = getLeafSpeciesId();
        const determinedSp = leafSpId ? getSpeciesDef(leafSpId) : null;
        const determinedGenus = determinedSp ? (getGenusDef(determinedSp.genusId) || NO_GENUS) : null;
        const reachableList = getReachableSpecies();
        const reachableCount = reachableList.length;

        // 决定右侧档案展示哪个物种（已定型时默认展示定型物种，但允许点任意卡片查看信息）
        let inspectId = state.inspectedSpeciesId;
        if (!inspectId || !getSpeciesDef(inspectId)) {
          inspectId = leafSpId || (reachableList[0] && reachableList[0].id) || SPECIES_CATALOG[0].id;
          state.inspectedSpeciesId = inspectId;
        }
        const selSp = getSpeciesDef(inspectId) || SPECIES_CATALOG[0];
        const selGenus = getGenusDef(selSp.genusId) || GENERA[0];
        const selRoute = getSpeciesRouteStatus(selSp.id);
        const imprints = getImprints();

        // 0. 顶部标题与路线状态
        const headerTitle = document.getElementById('speciesHeaderTitle');
        const routeBadge = document.getElementById('speciesRouteBadge');
        const predNameEl = document.getElementById('predictedSpeciesName');
        const bonusEl = document.getElementById('era0GenusBonusTag');
        const hab = HABITAT_OPTIONS.find(h => h.id === (state.selectedHabitatId || 'valley')) || HABITAT_OPTIONS[0];

        if (determinedSp && determinedGenus) {
          if (headerTitle) headerTitle.textContent = `终点物种：${determinedSp.name}（${determinedGenus.name}）`;
          if (routeBadge) {
            routeBadge.textContent = `类群加成已生效`;
            routeBadge.className = 'text-xs mono px-2 py-0.5 rounded bg-teal-700 text-amber-50 border border-teal-800 font-semibold';
          }
          if (predNameEl) predNameEl.textContent = `${determinedSp.name} · ${hab.name}`;
          if (bonusEl) bonusEl.textContent = `类群加成：${determinedGenus.era0Desc}`;
        } else {
          const k = getKingdom();
          if (headerTitle) headerTitle.textContent = '路线展望 · 23 种族';
          if (routeBadge) {
            routeBadge.textContent = `可达 ${reachableCount} / ${SPECIES_CATALOG.length} 族`;
            routeBadge.className = 'text-xs mono px-2 py-0.5 rounded bg-teal-100 text-teal-900 border border-teal-300 font-semibold';
          }
          if (predNameEl) predNameEl.textContent = k ? `${KINGDOM_NAMES[k]}路线 · 剩余 ${reachableCount} 族` : '尚未分界 · 23 族可达';
          if (bonusEl) bonusEl.textContent = '';
        }

        // 0B. 进化印记与已选分岔条
        const impBar = document.getElementById('imprintsSummaryBar');
        if (impBar) {
          if (!imprints.length) {
            impBar.innerHTML = '<span class="font-bold text-amber-950">进化印记：</span><span class="text-stone-600">暂无（选择早期分岔后带入石器时代）</span>';
          } else {
            impBar.innerHTML = `<span class="font-bold text-amber-950 shrink-0">路线印记 (${imprints.length})：</span>` + imprints.map(x => {
              const cls = x.group.imprint
                ? 'bg-teal-50 text-teal-900 border-teal-300'
                : (x.group.big ? 'bg-amber-100 text-amber-950 border-amber-400 font-bold' : 'bg-white text-stone-800 border-stone-300');
              return `<span class="px-2 py-0.5 rounded border text-xs cursor-default ${cls}" data-tip-title="${x.node.name}" data-tip-body="${x.node.desc}" data-tip-effect="${x.node.effectDesc || x.node.pros || ''}">${x.node.name}</span>`;
            }).join('');
          }
        }

        // 1. Filter Bar（含「可达」与「全部」以及 9 个类群）
        const filterBar = document.getElementById('genusFilterBar');
        if (filterBar) {
          const tabs = [
            { id: 'all', label: `全部 (${SPECIES_CATALOG.length})` },
            { id: 'reachable', label: `仍可达 (${reachableCount})` },
            ...GENERA.map(g => ({ id: g.id, label: g.shortName }))
          ];
          filterBar.innerHTML = tabs.map(t => {
            const on = curFilter === t.id;
            return `<button data-genus-filter="${t.id}" class="px-2 py-0.5 rounded text-xs border transition ${
              on ? 'bg-teal-700 text-amber-50 border-teal-800 font-semibold shadow-2xs' : 'bg-white hover:bg-amber-50 text-stone-700 border-stone-300'
            }">${t.label}</button>`;
          }).join('');
        }

        // 2. Render 23 Species Outlook Cards Grid（排序：已定型 → 仍可达 → 已锁死）
        const grid = document.getElementById('speciesCardsGrid');
        if (grid) {
          let visibleSpecies = SPECIES_CATALOG.slice();
          if (curFilter === 'reachable') {
            visibleSpecies = visibleSpecies.filter(sp => getSpeciesRouteStatus(sp.id).status !== 'locked');
          } else if (curFilter !== 'all') {
            visibleSpecies = visibleSpecies.filter(sp => sp.genusId === curFilter);
          }
          const orderRank = { determined: 0, reachable: 1, locked: 2 };
          visibleSpecies.sort((a, b) => {
            const sa = getSpeciesRouteStatus(a.id), sb = getSpeciesRouteStatus(b.id);
            if (orderRank[sa.status] !== orderRank[sb.status]) return orderRank[sa.status] - orderRank[sb.status];
            return sa.stepsLeft - sb.stepsLeft;
          });

          grid.innerHTML = visibleSpecies.map(sp => {
            const g = getGenusDef(sp.genusId) || GENERA[0];
            const st = getSpeciesRouteStatus(sp.id);
            const isSel = sp.id === inspectId;
            const isDet = st.status === 'determined';
            const isLocked = st.status === 'locked';
            const statusPill = isDet
              ? '<span class="text-xs px-1.5 py-0.5 rounded bg-teal-700 text-white font-bold shrink-0">✓ 定型</span>'
              : (isLocked
                ? '<span class="text-xs px-1.5 py-0.5 rounded bg-stone-200 text-stone-500 font-medium shrink-0">锁死</span>'
                : `<span class="text-xs px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-900 border border-emerald-300 font-semibold shrink-0">${st.stepsLeft}步</span>`);
            return `
              <button data-select-species="${sp.id}" class="sf-compact-card text-left rounded-lg border transition flex flex-col justify-between gap-1 ${
                isDet
                  ? 'bg-teal-50/90 border-teal-700 ring-1 ring-teal-600/50 shadow-xs'
                  : (isSel
                    ? 'bg-amber-50/95 border-teal-700 ring-1 ring-teal-600/45 shadow-xs'
                    : (isLocked
                      ? 'bg-stone-100/80 border-stone-200 opacity-55 hover:opacity-85'
                      : 'bg-white/95 hover:bg-amber-50/40 border-stone-300 hover:border-teal-500'))
              }">
                <div class="w-full flex items-center gap-2 pointer-events-none">
                  ${renderSpeciesIconHtml(sp, 'w-9 h-9')}
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center justify-between gap-1">
                      <span class="text-sm font-bold ${isLocked ? 'text-stone-600 line-through decoration-stone-400' : 'text-stone-900'} truncate">${isSel ? '▸ ' : ''}${sp.name}</span>
                      ${statusPill}
                    </div>
                    <div class="flex flex-wrap items-center gap-1 mt-1">
                      <span class="text-xs px-1.5 py-0.5 rounded border font-semibold ${g.badgeCls}">${g.shortName}</span>
                    </div>
                  </div>
                </div>
              </button>
            `;
          }).join('');
        }

        // 3. Right-hand Dossier & Route Status + Founding Habitat Selector
        const box = document.getElementById('traitChoicesContainer');
        const routeBannerHtml = selRoute.status === 'determined'
          ? '<div class="rounded px-2.5 py-1.5 bg-teal-50 border border-teal-400 text-xs text-teal-950 font-semibold">✓ 已抵达此物种，类群加成已生效。</div>'
          : (selRoute.status === 'locked'
            ? `<div class="rounded px-2.5 py-1.5 bg-rose-50 border border-rose-200 text-xs text-rose-800">🔒 已互斥锁死：${selRoute.reason}</div>`
            : `<div class="rounded px-2.5 py-1.5 bg-emerald-50/80 border border-emerald-200 text-xs text-emerald-950">✓ 可达（还需 ${selRoute.stepsLeft} 步）${selRoute.remainingForks.length ? ` · 关键分岔：${selRoute.remainingForks.map(f => `「${f.short || f.name}」`).join(' → ')}` : ''}</div>`);

        const recHab = getRecommendedHabitat(determinedSp || selSp);
        box.innerHTML = `
          <div class="rounded-lg bg-white border border-stone-300 p-2.5 shadow-2xs space-y-1.5">
            <div class="flex items-center gap-2.5 border-b border-stone-200 pb-1.5">
              ${renderSpeciesIconHtml(selSp, 'w-12 h-12')}
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center justify-between gap-1">
                  <div>
                    <span class="text-sm font-bold text-stone-900">${selSp.name}</span>
                    <span class="text-xs text-stone-500 ml-1">${selGenus.name} · ${selSp.clade}</span>
                  </div>
                  <span class="text-xs px-1.5 py-0.5 rounded border font-semibold ${selGenus.badgeCls}">${selGenus.era0Desc}</span>
                </div>
                <p class="text-xs text-stone-700 leading-snug mt-1">${selSp.lore}</p>
              </div>
            </div>
            ${routeBannerHtml}
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs">
              <div class="rounded p-2 bg-teal-50/70 border border-teal-200">
                <div class="font-bold text-teal-950">类群共性 · ${selGenus.sharedTrait.name}</div>
                <div class="text-stone-700 mt-0.5 leading-snug">${selGenus.sharedTrait.desc}</div>
              </div>
              ${selSp.posTraits.map(pt => `
                <div class="rounded p-2 bg-emerald-50/70 border border-emerald-200">
                  <div class="font-bold text-emerald-950">优点 · ${pt.name}</div>
                  <div class="text-stone-700 mt-0.5 leading-snug">${pt.desc}</div>
                </div>
              `).join('')}
              <div class="rounded p-2 bg-rose-50/70 border border-rose-200">
                <div class="font-bold text-rose-950">短板 · ${selSp.negTrait.name}</div>
                <div class="text-stone-700 mt-0.5 leading-snug">${selSp.negTrait.desc}</div>
              </div>
            </div>
          </div>

          <div class="rounded-lg bg-white border border-stone-300 px-2.5 py-2 shadow-2xs">
            <div class="flex items-center justify-between gap-1 mb-1.5">
              <span class="text-xs font-bold text-stone-800">初始落脚地形（带入石器时代）</span>
            </div>
            <div class="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
              ${HABITAT_OPTIONS.map(o => {
                const active = (state.selectedHabitatId || 'valley') === o.id;
                const isRec = o.id === recHab;
                return `
                  <button data-trait-group="habitat" data-trait-id="${o.id}" class="sf-compact-card text-left rounded-lg border transition ${active ? 'bg-amber-50 border-amber-600 text-stone-900 shadow-xs ring-1 ring-amber-500/40' : 'bg-stone-50/80 border-stone-200 hover:border-teal-500 text-stone-700'}">
                    <div class="text-xs font-bold flex items-center justify-between gap-1 pointer-events-none">
                      <span class="truncate">${o.name}</span>
                      <span class="shrink-0 flex items-center gap-1">${isRec ? '<span class="text-xs px-1 rounded bg-teal-100 text-teal-800 font-semibold">契合</span>' : ''}${active ? '<span class="text-amber-700">✓</span>' : ''}</span>
                    </div>
                  </button>
                `;
              }).join('')}
            </div>
          </div>
        `;

        const prevBtn = document.getElementById('btnPreviewSpecies3D');
        if (prevBtn) {
          prevBtn.textContent = previewSpecies3D ? '↺ 退出预览' : `👁 预览「${selSp.name}」`;
          prevBtn.className = previewSpecies3D
            ? 'px-2.5 py-1 rounded border border-teal-800 bg-teal-700 text-white text-xs font-semibold transition shadow-2xs'
            : 'px-2.5 py-1 rounded border border-teal-600 bg-white hover:bg-teal-50 text-teal-900 text-xs font-semibold transition shadow-2xs';
        }

        const finBtn = document.getElementById('btnFinalizeSpecies');
        const canFin = !!determinedSp && !isCrisisBlockingEvo();
        finBtn.disabled = !canFin;
        finBtn.textContent = canFin
          ? (state.speciesFinalized ? `查看「${determinedSp.name}」档案仪式 →` : `诞生智慧 · 确认「${determinedSp.name}」→`)
          : (determinedSp ? '请先渡过当前危机' : '需先抵达终点物种');
      }

      function renderSpeciesSummary() {
        const card = document.getElementById('speciesSummaryCard');
        if (!state.speciesFinalized) {
          card.classList.add('hidden');
          return;
        }
        card.classList.remove('hidden');
        document.getElementById('speciesSummaryName').textContent = state.speciesFinalized.name;
        const impNames = (state.era0Result && state.era0Result.imprints ? state.era0Result.imprints : getImprints().map(x => ({ name: x.node.name })))
          .map(x => x.name).join(' · ');
        const traitsHtml = (state.speciesFinalized.traits || [])
          .map(t => `<div>• <strong>${t.name}</strong>：${t.desc}</div>`)
          .join('');
        const impHtml = impNames ? `<div class="pt-1 mt-1 border-t border-amber-300/70 text-amber-950">• <strong>进化印记</strong>：${impNames}</div>` : '';
        document.getElementById('speciesSummaryTraits').innerHTML = traitsHtml + impHtml;
      }

      function renderQueue() {
        const maxQ = getMaxQueue();
        document.getElementById('queueCountBadge').textContent = `${state.queue.length}/${maxQ}`;
        const box = document.getElementById('queueList');
        if (!state.queue.length) {
          box.innerHTML = '<div class="text-stone-400 text-xs py-1.5 text-center bg-stone-50/70 rounded border border-dashed border-stone-200">空闲（Q+点排队）</div>';
          return;
        }
        box.innerHTML = state.queue.map((item, idx) => `
          <div class="flex items-center justify-between px-2 py-1 rounded bg-amber-50/70 border border-stone-300/80">
            <span class="truncate font-medium text-stone-800">${idx + 1}. ${item.label}</span>
            <button data-qremove="${idx}" class="text-stone-400 hover:text-rose-700 font-bold px-1">✕</button>
          </div>
        `).join('');
      }

      function renderLogs() {
        const box = document.getElementById('logContainer');
        const list = state.logFilter === 'all'
          ? state.logs
          : state.logs.filter(l => l.type === state.logFilter);

        box.innerHTML = list.map(l => {
          const style = l.type === 'milestone'
            ? 'bg-amber-50/95 border-amber-300 text-stone-800'
            : (l.type === 'crisis' ? 'bg-rose-50/90 border-rose-300 text-stone-800' : 'bg-stone-50/90 border-stone-200 text-stone-700');
          const tColor = l.type === 'milestone' ? 'text-amber-800 font-bold' : (l.type === 'crisis' ? 'text-rose-800 font-bold' : 'text-teal-800 font-semibold');
          return `
            <div class="rounded border px-2 py-1.5 ${style}">
              <span class="mono text-xs ${tColor}">[${l.time}]</span>
              <span class="ml-1">${l.text}</span>
            </div>
          `;
        }).join('');
      }

      // 按当前所选路线计算进度（23 条路线每一条都在抵达终点物种时到 95%，举行仪式后到 100%）
      function computeProgressPct(s = state) {
        if (s.speciesFinalized && getLeafSpeciesId(s)) return 100;
        if (getLeafSpeciesId(s)) return 95;
        const reachLeaves = EVO_NODES.filter(n => n.isLeaf && !isNodeLocked(n, s));
        if (!reachLeaves.length) return 0;
        let bestRatio = 0;
        for (const lf of reachLeaves) {
          const chain = getPathToNode(lf.id);
          const done = chain.filter(id => !!(s.techs && s.techs[id])).length;
          const r = done / Math.max(1, chain.length);
          if (r > bestRatio) bestRatio = r;
        }
        const earlyImprintsDone = (getGroupChoice('imprint1', s) ? 1 : 0) + (getGroupChoice('imprint2', s) ? 1 : 0);
        return Math.min(94, Math.round(bestRatio * 92 + earlyImprintsDone * 1));
      }

      // 左侧五格进度条：全 23 条路线统一 细胞 → 原核 → 真核 → 多细胞 → 智慧
      let stepperKey = '';
      function renderStepper() {
        const evo = getEvoStage();
        const stages = [
          { label: '细胞', done: !!state.techs.lipid_vesicle },
          { label: '原核', done: !!state.techs.rna_translation && !!state.techs.nucleic_replication },
          { label: '真核', done: !!state.techs.eukaryote },
          { label: '多细胞', done: hasEvoFlag('multicell') },
          { label: '智慧', done: !!evo.finale }
        ];
        const key = stages.map(st => st.label + (st.done ? 1 : 0)).join('|');
        if (key === stepperKey) return;
        stepperKey = key;
        document.getElementById('eraStepper').innerHTML = stages.map(st => `
          <div class="flex-auto whitespace-nowrap rounded px-1 py-0.5 border text-xs font-semibold ${st.done ? 'bg-teal-700 text-amber-50 border-teal-800' : 'bg-stone-100 text-stone-500 border-stone-300/80'}">
            ${st.label}
          </div>
        `).join('');
      }

      // 「下一步」提示：危机 → 第一层膜 → 下一个能研究的里程碑 → 开放的分岔 → 抵达终点物种仪式
      function computeNextGoal() {
        const c = state.activeCrisis && getCrisisDef(state.activeCrisis);
        if (c) return c.goal || `⚠ 先解除「${c.title}」`;
        if (!hasEvoFlag('multicell') && (state.structures.membrane || 0) < 1) return '攒 14 RNA 造第 1 层「细胞膜」';
        const evo = getEvoStage();
        const nextTech = EVO_NODES.find(n => n.kind === 'tech' && isNodeAvailable(n));
        if (nextTech) return nextTech.goalHint || `研究「${nextTech.name}」`;
        const openGroups = Object.values(EVO_GROUPS).filter(g =>
          !getGroupChoice(g.id) && EVO_NODES.some(n => n.group === g.id && isNodeAvailable(n)));
        if (openGroups.length) {
          const mainG = openGroups.find(g => !g.imprint) || openGroups[0];
          return `去「分岔」页选：${mainG.title}`;
        }
        const actSp = getActiveSpeciesDef();
        if (evo.finale && !state.speciesFinalized) {
          return actSp ? `已演化为「${actSp.name}」！去「种族」页举行智慧仪式` : '去「种族」页举行智慧仪式';
        }
        if (state.speciesFinalized) return '史前通关！随时可复制存档进入石器时代';
        return '继续积累资源推进演化';
      }

      function refreshFastUI() {
        renderResources();
        renderCrisisBanner();
        renderEcoEventPill();
        renderStepper();

        // Update badges cleanly without clobbering active mouse click targets!
        renderMutationsPanel(activeTab !== 'mutations');
        renderGenePanel(activeTab !== 'dna');
        renderTechTree(activeTab !== 'tree');
        if (activeTab === 'evolve') renderEvolveGrid(false);

        const s = state.structures;
        const evo = getEvoStage();
        const tierInfo = getActiveStructureTier(state, evo);
        const actGenus = getActiveGenusDef();
        const actSp = getActiveSpeciesDef();
        const morphName = getOrganismStageLabel();
        const overlayParts = [morphName];
        if (tierInfo.tier === 1) {
          overlayParts.push(`膜 ${s.membrane || 0}`, `细胞器 ${s.organelle || 0}`);
          if ((s.mitochondria || 0) > 0) overlayParts.push(`线粒体 ${s.mitochondria}`);
        } else {
          const tierDefs = STRUCTURES.filter(d => d.eraTier === tierInfo.tier && d.realm === tierInfo.realm);
          const built = tierDefs.filter(d => (s[d.id] || 0) > 0);
          (built.length ? built : tierDefs).slice(0, 3).forEach(d => {
            const disp = getStructureDisplay(d, evo);
            overlayParts.push(`${disp.short || disp.name} ${s[d.id] || 0}`);
          });
        }
        document.getElementById('overlayStatus').textContent = overlayParts.join(' · ');

        const pct = computeProgressPct(state);
        document.getElementById('statMilestonePct').textContent = `${pct}%`;
        document.getElementById('milestoneBar').style.width = `${pct}%`;
        document.getElementById('nextGoalText').textContent = computeNextGoal();

        document.getElementById('statGlobalMult').textContent = `${Math.round(getGlobalMultiplier() * 100)}%`;
        const immLabelEl = document.getElementById('statImmunityLabel');
        if (immLabelEl) {
          let immLabel = '杀毒防御';
          if (evo.rank >= 4) {
            if (evo.kingdom === 'plant') immLabel = isFlytrapRoute(state, evo) ? '捕虫与防啃' : '防啃抗虫';
            else if (evo.kingdom === 'fungi') immLabel = '抗菌护网';
            else immLabel = '捕猎与防卫';
          }
          if (immLabelEl.textContent !== immLabel) immLabelEl.textContent = immLabel;
        }
        const defLv = getDefenseLevel();
        document.getElementById('statImmunity').textContent = defLv > 0 ? `自动 Lv.${defLv}` : '手动点击';
        const imprints = getImprints();
        document.getElementById('statMutationCount').textContent = `${imprints.length} 项`;

        const reachCount = getReachableSpecies().length;
        const gEl = document.getElementById('statActiveGenus');
        if (gEl) {
          if (actSp) gEl.textContent = `${actGenus.shortName} · ${actSp.name}`;
          else if (evo.kingdom) gEl.textContent = `${KINGDOM_NAMES[evo.kingdom]} · 可达 ${reachCount} 族`;
          else gEl.textContent = `未定 · 可达 ${reachCount} 族`;
        }
        const spBadge = document.getElementById('speciesTabBadge');
        if (spBadge) {
          spBadge.textContent = state.speciesFinalized ? '✓' : (evo.finale ? '可定型!' : `${reachCount}`);
          spBadge.className = evo.finale && !state.speciesFinalized
            ? 'ml-1 px-1.5 py-0.5 rounded-full bg-amber-600 text-white text-xs mono font-bold'
            : (state.speciesFinalized
              ? 'ml-1 px-1.5 py-0.5 rounded-full bg-teal-700 text-amber-50 text-xs mono font-bold'
              : 'ml-1 px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-900 text-xs mono font-semibold');
        }

        const sd = getSeasonDisplay(state.seasonIdx, evo, getSceneInfo());
        const seasonEl = document.getElementById('seasonBadge');
        if (seasonEl) {
          seasonEl.textContent = `${sd.name} · ${sd.shortBonus}`;
          seasonEl.setAttribute('data-tip-title', `${sd.name}（${sd.envLabel}）`);
          seasonEl.setAttribute('data-tip-body', `${sd.desc}。约 ${Math.max(1, Math.ceil(40 - (state.seasonTimer || 0)))} 秒后平滑过渡至下一季。`);
          seasonEl.setAttribute('data-tip-effect', `当前气候效果：${sd.shortBonus}`);
        }
        document.getElementById('elapsedTime').textContent = formatAgeMa(state.ageMa, true);

        let stageLabel = evo.stageLabel || '原初细胞';
        if (state.speciesFinalized) stageLabel = state.speciesFinalized.name;
        document.getElementById('stageBadge').textContent = stageLabel;

        const buffEl = document.getElementById('statBuffStatus');
        if (state.activeCrisis) {
          const crisisDef = getCrisisDef(state.activeCrisis);
          buffEl.textContent = (crisisDef && crisisDef.statusLabel) || '⚠ 危机受抑';
          buffEl.className = 'mono font-bold text-rose-700 truncate';
        } else if (state.ecoBuff && state.ecoBuff.remainingSec > 0) {
          buffEl.textContent = `${state.ecoBuff.name} (${Math.ceil(state.ecoBuff.remainingSec)}s)`;
          buffEl.className = 'mono font-bold text-teal-800 truncate';
        } else if (state.activeBuff && state.activeBuff.remainingSec > 0) {
          buffEl.textContent = `${state.activeBuff.name} (${Math.ceil(state.activeBuff.remainingSec)}s)`;
          buffEl.className = 'mono font-bold text-amber-700 truncate';
        } else {
          buffEl.textContent = sd.envLabel;
          buffEl.className = 'mono text-stone-600 truncate';
        }

        // Live-refresh Hover Inspector countdown or stage-adapted default tip!
        refreshActiveInspector();
      }

      function renderAllPanels(forceRebuild = false) {
        renderEvolveGrid(forceRebuild);
        renderMutationsPanel(false);
        renderGenePanel(false);
        renderTechTree(false);
        renderSpeciesPanel();
        renderSpeciesSummary();
        renderQueue();
        refreshFastUI();
      }

      /* =====================================================================
       * 7. LIVE FORMULA INSPECTOR + GLOBAL FLOATING HOVER TOOLTIP
       * ===================================================================== */
      let lastDefaultTipKey = '';

      function showFloatingTip(info, x, y, isRefresh = false) {
        const tip = typeof window !== 'undefined' ? window.STARFIRE_TOOLTIP : null;
        if (!tip || !info) return;
        if (isRefresh && !tip.isActive()) return;
        tip.show(info, x, y);
      }

      function hideFloatingTip(immediate = false) {
        const tip = typeof window !== 'undefined' ? window.STARFIRE_TOOLTIP : null;
        if (tip) tip.hide(immediate);
      }

      function setInspector(title, tag, desc, meta) {
        document.getElementById('hoverTitle').textContent = title;
        document.getElementById('hoverTag').textContent = tag;
        document.getElementById('hoverDesc').textContent = desc;
        document.getElementById('hoverMeta').innerHTML = meta;
      }

      function refreshDefaultInspectorTip(evo = getEvoStage()) {
        if (hoveredTarget) return;
        const key = `${evo.rank < 4 ? 'cell' : (evo.kingdom || 'animal')}|${evo.habitat || 'water'}|${isFlytrapRoute(state, evo) ? 'ft' : 'n'}|${cellView.mode}`;
        if (key === lastDefaultTipKey) return;
        lastDefaultTipKey = key;

        if (cellView.mode === 'cell') {
          setInspector(
            '微观细胞内部',
            '细胞视图',
            '悬停细胞器、细胞壁或液泡查看详卡，点击细胞质可采集 RNA。',
            '滚轮缩小或按 Esc 返回外部场景'
          );
          return;
        }
        if (evo.rank < 4) {
          setInspector(
            '点热泉采 RNA · 点细胞看内部',
            '提示',
            '鼠标移至任意卡片、资源或画布地标，立即显示详卡、效果公式与攒齐时间。',
            'Ctrl/Shift/Alt 批量 · Q+点排队'
          );
          return;
        }
        if (evo.kingdom === 'plant') {
          if (isFlytrapRoute(state, evo)) {
            setInspector(
              '光合蓄能 · 伺机捕虫',
              '提示',
              '飞虫经过时点击合拢捕虫夹加餐，害虫啃叶时点击释放毒腺驱赶。',
              '点主角放大观察植物细胞 · 滚轮缩放'
            );
          } else if (evo.habitat === 'water') {
            setInspector(
              '随潮光合 · 驱逐海胆',
              '提示',
              '海胆啃藻时点击释放苦碱，矿质鱼群游过时点击汲取养分。',
              '点主角放大观察植物细胞 · 滚轮缩放'
            );
          } else {
            setInspector(
              '根叶蓄能 · 林下补肥',
              '提示',
              '遇到腐叶堆点击加速吸收，害虫来袭时点击分泌苦碱棘刺驱赶。',
              '点主角放大观察植物细胞 · 滚轮缩放'
            );
          }
          return;
        }
        if (evo.kingdom === 'fungi') {
          setInspector(
            '菌丝分解 · 抗菌护网',
            '提示',
            '遇到倒木残骸点击收获丰厚生物质，竞争霉菌出现时点击抗菌驱逐。',
            '点主角放大观察真菌细胞 · 滚轮缩放'
          );
          return;
        }
        setInspector(
          '采补资源 · 追捕猎物',
          '提示',
          '天敌袭扰时点击反击解除减产；发现猎物不会扣产出，点击追捕大赚养分。',
          '点主角放大观察动物细胞 · 滚轮缩放'
        );
      }

      function describeStructOwnedTotal(def, owned) {
        if (!owned || owned <= 0) return '';
        const parts = [];
        if (def.rates) {
          for (const [k, v] of Object.entries(def.rates)) {
            parts.push(`${RESOURCES[k]?.name || k} +${fmt(v * owned)}/s`);
          }
        }
        if (def.caps) {
          for (const [k, v] of Object.entries(def.caps)) {
            parts.push(`${RESOURCES[k]?.name || k}上限 +${fmt(v * owned)}`);
          }
        }
        if (def.capAllPct) parts.push(`全上限 +${Math.round(def.capAllPct * owned * 100)}%`);
        if (def.globalPct) parts.push(`总产出 +${Math.round(def.globalPct * owned * 100)}%`);
        if (def.genePts) parts.push(`基因点 +${def.genePts * owned}`);
        if (def.defenseLv) parts.push(`防卫 Lv.${def.defenseLv * owned}`);
        return parts.length ? `已建 ${owned} 级基础累计：${parts.join(' · ')}` : '';
      }

      function inspectStructure(structId, opts = null, clientX, clientY, isRefresh = false) {
        const def = STRUCT_BY_ID[structId];
        if (!def) return;
        const evo = getEvoStage();
        const disp = getStructureDisplay(def, evo, opts);
        const tierInfo = getActiveStructureTier(state, evo);
        const owned = state.structures[def.id] || 0;
        const isGhost = !!(opts && opts.ghost);
        const isRetired = !isGhost && !(opts && opts.forceCell) && (def.eraTier !== tierInfo.tier || def.realm !== tierInfo.realm);

        if (isGhost) {
          setInspector(
            `🔒 ${disp.name}`,
            '待解锁',
            `${disp.desc}（${disp.effectDesc}）`,
            `<span class="text-amber-800 font-semibold">${def.unlockHint}</span>`
          );
          showFloatingTip({
            title: `🔒 ${disp.name}`,
            tag: disp.tag || '待解锁',
            desc: disp.desc,
            effect: `每级效果：${disp.effectDesc}`,
            extra: `解锁条件：${def.unlockHint}`
          }, clientX, clientY, isRefresh);
          return;
        }

        if (isRetired) {
          const totalLine = describeStructOwnedTotal(def, owned);
          setInspector(
            `${disp.name} (Lv.${owned})`,
            '已固化前代基础',
            `${disp.desc}（${disp.effectDesc}）`,
            '<span class="text-teal-800 font-semibold">前代构造已固化，持续提供底层产出与上限</span>'
          );
          showFloatingTip({
            title: `${disp.name} (Lv.${owned})`,
            tag: '已固化',
            desc: disp.desc,
            effect: `每级效果：${disp.effectDesc}`,
            lines: totalLine ? [totalLine] : [],
            extra: '前代基础永久生效，不占用当前阶建造位'
          }, clientX, clientY, isRefresh);
          return;
        }

        const bulk = getBulkInfo(def);
        const capBlock = isCapBlocked(bulk.cost);
        const wait = estimateWaitSeconds(bulk.cost);
        let waitStr = '';
        let waitPlain = '';
        if (capBlock) {
          waitPlain = `上限不足：先提高 ${RESOURCES[capBlock].name} 上限`;
          waitStr = `<span class="text-rose-700 font-bold">${waitPlain}</span>`;
        } else if (bulk.affordable) {
          waitPlain = `资源充足，可建造 ×${bulk.count}（按住 Q 排队）`;
          waitStr = `<span class="text-teal-800 font-semibold">${waitPlain}</span>`;
        } else if (wait === null) {
          waitPlain = '暂无自动产出，请先点击画布地标采集';
          waitStr = waitPlain;
        } else {
          waitPlain = `预计 ${Math.ceil(wait)} 秒攒够（×${bulk.count}）`;
          waitStr = waitPlain;
        }
        const totalLine = describeStructOwnedTotal(def, owned);
        setInspector(
          `${disp.name} (Lv.${owned})`,
          `涨价 ×${getEffectiveScale(def)}`,
          `${disp.desc}（${disp.effectDesc}）`,
          waitStr
        );
        showFloatingTip({
          title: `${disp.name} (Lv.${owned})`,
          tag: `${disp.tag} · ×${getEffectiveScale(def)}`,
          desc: disp.desc,
          effect: `每级：${disp.effectDesc}`,
          lines: totalLine ? [totalLine] : [],
          costHtml: `消耗 (×${bulk.count})：${formatInlineCost(bulk.cost)}`,
          extra: waitPlain
        }, clientX, clientY, isRefresh);
      }

      function inspectTech(techId, clientX, clientY, isRefresh = false) {
        const t = EVO_BY_ID[techId];
        if (!t) return;
        const cost = getNodeCost(t);
        const wait = estimateWaitSeconds(cost);
        const gateCrisis = isCrisisBlockingEvo();
        const done = !!state.techs[t.id];
        const locked = isNodeLocked(t);
        const avail = isNodeAvailable(t);
        let meta;
        if (done) meta = t.kind === 'fork' ? '✓ 已选定此分岔' : '✓ 已研究完成';
        else if (locked) meta = getNodeLockReason(t) || '此路线已因前置分岔封闭';
        else if (gateCrisis && isNodeAvailable(t, state, true)) meta = `⚠ 需先解除「${gateCrisis.title}」`;
        else if (!avail) meta = getMissingPrereqText(t) || '前置条件尚未满足';
        else if (canAfford(cost)) meta = t.kind === 'fork' ? '资源充足，点击拍板此分岔' : '资源充足，点击立刻突破';
        else if (isCapBlocked(cost)) meta = `上限不足：需扩充 ${RESOURCES[isCapBlocked(cost)].name} 上限`;
        else meta = (wait && isFinite(wait)) ? `预计还差 ${Math.ceil(wait)} 秒攒够` : '先积累对应资源或扩充上限';

        let effectLine = t.pros ? `长处：${t.pros}` : (t.effectDesc ? `效果：${t.effectDesc}` : '');
        if (!effectLine) {
          const unlockedStructs = STRUCTURES.filter(s => s.unlockHint && s.unlockHint.includes(t.name)).map(s => s.name);
          if (unlockedStructs.length) {
            effectLine = `解锁构造：${unlockedStructs.slice(0, 3).join('、')}`;
          } else if (t.effects && Object.keys(t.effects).length) {
            const efParts = [];
            if (t.effects.global_mult) efParts.push(`全产出 ×${t.effects.global_mult}`);
            if (t.effects.cap_all_mult) efParts.push(`全上限 ×${t.effects.cap_all_mult}`);
            if (t.effects.click_rna_base) efParts.push(`手动采 RNA 提升至 ${t.effects.click_rna_base}`);
            if (t.effects.dna_click_gain) efParts.push(`手合 DNA 提升`);
            if (t.effects.gene_bonus) efParts.push(`额外基因点 +${t.effects.gene_bonus}`);
            if (efParts.length) effectLine = `效果：${efParts.join(' · ')}`;
          }
          if (!effectLine && t.goalHint) effectLine = `作用：${t.goalHint}`;
        }
        const lines = [];
        if (t.cons) lines.push(`短处：${t.cons}`);
        if (t.kind === 'fork' && !done && !locked) lines.push('互斥分岔：选定后其余分支将永久封闭');
        if (t.crisis) {
          const cd = getCrisisDef(t.crisis);
          if (cd) lines.push(`${state.resolvedCrises[t.crisis] ? '✓ 已渡过危机' : '⚠ 将触发危机'}：${cd.title}`);
        }
        if (t.isLeaf && t.species) {
          const sp = getSpeciesDef(t.species);
          const g = sp && getGenusDef(sp.genusId);
          if (sp && g) lines.push(`定型种族：${sp.name}（${g.name} · ${g.era0Desc}）`);
        }

        const tag = t.isLeaf ? '终点物种' : (t.kind === 'fork' ? '进化分岔' : '演化突破');
        const extra = t.pros ? `长处：${t.pros}${t.cons ? '；短处：' + t.cons : ''}` : (t.effectDesc || '');
        setInspector(t.name, tag, extra ? `${t.desc}（${extra}）` : t.desc, meta);

        const hasCost = !done && !locked && Object.keys(cost).length > 0;
        showFloatingTip({
          title: t.name,
          tag,
          desc: t.desc,
          effect: effectLine,
          lines,
          costHtml: hasCost ? `消耗：${formatInlineCost(cost)}` : '',
          extra: meta
        }, clientX, clientY, isRefresh);
      }

      function inspectGene(channelId, clientX, clientY, isRefresh = false) {
        const ch = GENE_CHANNELS.find(c => c.id === channelId);
        if (!ch) return;
        const pts = state.geneAlloc[ch.id] || 0;
        const total = getTotalGenePoints();
        const avail = Math.max(0, total - getUsedGenePoints());
        let curBonus = '';
        if (ch.id === 'replication') curBonus = `当前生效：RNA / DNA 自动产出 +${pts * 8}%`;
        else if (ch.id === 'synthesis') curBonus = `当前生效：蛋白质 / 生物质自动产出 +${pts * 9}%`;
        else if (ch.id === 'bioenergy') curBonus = `当前生效：ATP +${pts * 10}% · 全资源上限 +${pts * 4}%`;

        setInspector(`${ch.name} (${pts} 点)`, `可用 ${avail}/${total}`, ch.desc, curBonus);
        showFloatingTip({
          title: `${ch.name}（已投 ${pts} 点）`,
          tag: `可用 ${avail}/${total}`,
          desc: ch.desc,
          effect: curBonus,
          extra: '随时可免费增减调整，无惩罚'
        }, clientX, clientY, isRefresh);
      }

      function inspectSpecies(spId, clientX, clientY, isRefresh = false) {
        const sp = getSpeciesDef(spId);
        if (!sp) return;
        const g = getGenusDef(sp.genusId) || NO_GENUS;
        const st = getSpeciesRouteStatus(spId);
        const statusLine = st.status === 'determined'
          ? `✓ 已定型 · 类群加成已激活：${g.era0Desc}`
          : (st.status === 'locked'
            ? `🔒 已互斥锁死：${st.reason}`
            : `✓ 仍可达（还需 ${st.stepsLeft} 步）· 抵达后：${g.era0Desc}`);
        setInspector(
          `${sp.name}（${sp.clade}）`,
          g.name,
          `${sp.lore} 优点：${sp.posTraits.map(p => p.name).join('、')}；短板：${sp.negTrait.name}。`,
          statusLine
        );
        showFloatingTip({
          title: `${sp.name}（${sp.clade}）`,
          tag: g.shortName,
          desc: sp.lore,
          effect: `优点：${sp.posTraits.map(p => `${p.name}(${p.desc})`).join('；')}`,
          lines: [
            `短板：${sp.negTrait.name} — ${sp.negTrait.desc}`,
            `类群共性（${g.sharedTrait.name}）：${g.sharedTrait.desc}`
          ],
          extra: statusLine
        }, clientX, clientY, isRefresh);
      }

      function inspectHabitat(habId, clientX, clientY, isRefresh = false) {
        const hab = HABITAT_OPTIONS.find(h => h.id === habId);
        if (!hab) return;
        const active = (state.selectedHabitatId || 'valley') === hab.id;
        setInspector(hab.name, active ? '当前地形' : '初始地形', hab.desc, '带入第 1 时代 · 石器时代生效');
        showFloatingTip({
          title: hab.name,
          tag: active ? '✓ 已选' : '石器起点',
          desc: hab.desc,
          effect: '将作为你的石器时代初始落脚地形',
          extra: active ? '当前已选中' : '点击切换为此地形'
        }, clientX, clientY, isRefresh);
      }

      function inspectManualAction(kind, clientX, clientY, isRefresh = false) {
        const cMult = getClickBonusMult();
        if (kind === 'rna') {
          const rnaClick = evoEffect('click_rna_base') * cMult * pEvoRapidMult();
          const lbl = (document.getElementById('btnSynthRnaLabel') && document.getElementById('btnSynthRnaLabel').textContent) || '采集 RNA';
          const desc = '主动采集基础遗传物质，与点击画布主地标效果相同。';
          const effect = `每次点击：+${fmt(rnaClick)} RNA（点击倍率 ×${fmt(cMult)}）`;
          setInspector(lbl, '手动操作', desc, effect);
          showFloatingTip({ title: lbl, tag: '手动', desc, effect, extra: '前期攒资源与突破瓶颈时高效好用' }, clientX, clientY, isRefresh);
        } else {
          const rnaNeed = getDnaClickCost();
          const dnaClick = getDnaClickGain();
          const lbl = (document.getElementById('btnSynthDnaLabel') && document.getElementById('btnSynthDnaLabel').textContent) || '合成 DNA';
          const desc = '将富余的 RNA 逆转录合成为稳定双链 DNA。';
          const effect = `每次点击：消耗 ${rnaNeed} RNA → +${fmt(dnaClick)} DNA`;
          setInspector(lbl, '手动转化', desc, effect);
          showFloatingTip({
            title: lbl,
            tag: '转化',
            desc,
            effect,
            extra: state.resources.rna >= rnaNeed ? '当前 RNA 足够，点击立即合成' : `需至少 ${rnaNeed} RNA`
          }, clientX, clientY, isRefresh);
        }
      }

      function inspectResource(resId, clientX, clientY, isRefresh = false) {
        const r = RESOURCES[resId];
        if (!r) return;
        const rates = getRates();
        const caps = getCaps();
        const val = state.resources[resId] || 0;
        const cap = caps[resId] || 1;
        const rate = rates[resId] || 0;
        const sub = getResourceSub(resId, getEvoStage());
        const pct = Math.floor(Math.min(100, (val / cap) * 100));
        const etaFull = rate > 0 && val < cap ? `约 ${Math.ceil((cap - val) / rate)} 秒蓄满` : (val >= cap ? '储量已满，可扩充上限' : '暂无自动产出');
        const lines = [];
        const sd = getSeasonDisplay(state.seasonIdx, getEvoStage(), getSceneInfo());
        if (resId === 'rna' && sd.rnaMult !== 1) lines.push(`气候影响（${sd.name}）：×${sd.rnaMult.toFixed(2)}`);
        if ((resId === 'atp' || resId === 'protein') && sd.atpMult !== 1) lines.push(`气候影响（${sd.name}）：×${sd.atpMult.toFixed(2)}`);
        const ecoMom = (state.ecoMomentum && state.ecoMomentum[resId]) || 0;
        if (ecoMom > 0) lines.push(`生态动量：+${Math.round(ecoMom * 100)}%`);
        if (state.ecoBuff && state.ecoBuff.remainingSec > 0 && (state.ecoBuff.resId === resId || state.ecoBuff.resId === 'all')) {
          lines.push(`生态增益：${state.ecoBuff.name} (${Math.ceil(state.ecoBuff.remainingSec)}s)`);
        }

        setInspector(
          `${r.name}（${sub}）`,
          `${pct}%`,
          `当前 ${fmt(val)} / 上限 ${fmt(cap)}。`,
          `+${fmt(rate)}/s · 总倍率 ${Math.round(getGlobalMultiplier() * 100)}%`
        );
        showFloatingTip({
          title: `${r.name}（${sub}）`,
          tag: `${pct}%`,
          desc: `储量：${fmt(val)} / ${fmt(cap)}`,
          effect: `自动产出：+${fmt(rate)} / 秒（总倍率 ${Math.round(getGlobalMultiplier() * 100)}%）`,
          lines,
          extra: etaFull
        }, clientX, clientY, isRefresh);
      }

      // 地标说明：名字 / 介绍优先用地图布局里的 name、desc，没写就用小标签的第一个词
      const LANDMARK_DEFAULT_DESC = {
        rna: '能量充足的地方，点一下就能收集 RNA。',
        protein: '矿物多的地方，能帮小分子拼成蛋白质。',
        dna: '生命扎堆的地方，适合合成 DNA。',
        biomass: '食物多的地方，花点 ATP 就能收集生物质。'
      };
      function inspectLandmark(lmId, clientX, clientY, isRefresh = false) {
        const mult = getClickBonusMult();
        const role = Object.keys(LANDMARK_ACTION).find(r => LANDMARK_ACTION[r] === lmId);
        if (role) {
          const lm = getLandmark(role) || {};
          const title = lm.name || String(lm.label || '').split(/\s+/)[0] || '地标';
          const desc = lm.desc || LANDMARK_DEFAULT_DESC[role];
          let meta = '';
          if (role === 'rna') meta = `左键点击：+${fmt(evoEffect('click_rna_base') * mult * pEvoRapidMult())} RNA`;
          else if (role === 'protein') meta = `左键点击：花 1.5 RNA 合成 +${fmt(1.1 * mult)} 蛋白质`;
          else if (role === 'dna') meta = `左键点击：花 ${getDnaClickCost()} RNA 合成 +${fmt(getDnaClickGain())} DNA`;
          else if (role === 'biomass') meta = `左键点击：花 2 ATP 采集 +${fmt(1.4 * mult)} 生物质`;
          setInspector(title, '可点击', desc, meta);
          showFloatingTip({ title, tag: '画布地标', desc, effect: meta }, clientX, clientY, isRefresh);
        } else if (lmId === 'phage') {
          const enc = getActiveEncounter();
          const ttlStr = (enc.kind !== 'threat' && predator.ttl > 0) ? `（约 ${Math.ceil(predator.ttl)} 秒后离开）` : '';
          let meta = '';
          if (enc.kind === 'threat') {
            meta = `快点击驱赶（剩 ${predator.hp}/${predator.maxHp} 下），解除减产并赢取战利品`;
          } else if (enc.kind === 'decomp') {
            meta = `点击分解吸收（剩 ${predator.hp}/${predator.maxHp} 下）${ttlStr}，收获丰厚养分`;
          } else {
            meta = `点击追捕（剩 ${predator.hp}/${predator.maxHp} 下）${ttlStr}，不扣产出，捕获大赚一笔`;
          }
          setInspector(enc.name, enc.tag || '遭遇', enc.desc, meta);
          showFloatingTip({ title: enc.name, tag: enc.tag || '遭遇', desc: enc.desc, effect: meta }, clientX, clientY, isRefresh);
        } else if (lmId === 'vesicle') {
          const vTheme = getVesicleTheme(getEvoStage(), getSceneInfo());
          setInspector(vTheme.name, vTheme.tag, vTheme.desc, vTheme.inspectMeta);
          showFloatingTip({ title: vTheme.name, tag: vTheme.tag, desc: vTheme.desc, effect: vTheme.inspectMeta }, clientX, clientY, isRefresh);
        } else if (lmId === 'cell') {
          const evo = getEvoStage();
          const shownSp = evo.speciesId ? getSpeciesDef(evo.speciesId) : null;
          const zoomHint = evo.rank >= 4 ? '左键点击：放大观察单个细胞内部' : '左键点击：放大进入细胞内部';
          if (evo.showSpecies && shownSp) {
            const g = getGenusDef(shownSp.genusId) || NO_GENUS;
            const bonusText = getLeafSpeciesId() === shownSp.id ? `已激活类群加成：${g.era0Desc}` : `外观预览（未定型）`;
            const desc = `${shownSp.lore} 优点：${shownSp.posTraits.map(p => p.name).join('、')}；短板：${shownSp.negTrait.name}。`;
            setInspector(shownSp.name, g.name, desc, `${bonusText} · ${zoomHint}`);
            showFloatingTip({ title: shownSp.name, tag: g.name, desc, effect: bonusText, extra: zoomHint }, clientX, clientY, isRefresh);
          } else {
            const title = evo.label || '你的细胞';
            const desc = evo.heroDesc || '你的细胞里装着基因、核糖体和各种细胞器，数量越多，里面越热闹。';
            setInspector(title, '主角', desc, zoomHint);
            showFloatingTip({ title, tag: '主角', desc, extra: zoomHint }, clientX, clientY, isRefresh);
          }
        }
      }

      function refreshActiveInspector() {
        if (!hoveredTarget) {
          refreshDefaultInspectorTip(getEvoStage());
          return;
        }
        if (hoveredTarget.kind === 'struct') inspectStructure(hoveredTarget.id, null, undefined, undefined, true);
        else if (hoveredTarget.kind === 'ghost-struct') inspectStructure(hoveredTarget.id, { ghost: true }, undefined, undefined, true);
        else if (hoveredTarget.kind === 'retired-struct') inspectStructure(hoveredTarget.id, null, undefined, undefined, true);
        else if (hoveredTarget.kind === 'tech') inspectTech(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'gene') inspectGene(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'species') inspectSpecies(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'habitat') inspectHabitat(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'manual') inspectManualAction(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'res') inspectResource(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'landmark') inspectLandmark(hoveredTarget.id, undefined, undefined, true);
        else if (hoveredTarget.kind === 'cellpart') inspectCellPart(hoveredTarget.id, undefined, undefined, true);
      }

      /* =====================================================================
       * 8. SAVE / LOAD, OFFLINE GAINS & MULTI-STAGE VISUAL VERIFICATION HOOKS
       * ===================================================================== */
      function encodeSave() {
        state.lastSavedAt = Date.now();
        if (state.speciesFinalized && getLeafSpeciesId(state)) {
          state.era0Result = buildEra0Result(state);
        }
        return btoa(unescape(encodeURIComponent(JSON.stringify(state))));
      }

      function decodeSave(str) {
        return JSON.parse(decodeURIComponent(escape(atob(str.trim()))));
      }

      /* 存档迁移：把任意版本的存档对象变成当前版本（v5）的形状；不认识 / 不兼容就返回 null。
       * v4 及更早：进化树结构完全不同（用户已同意直接丢弃）。
       * 以后出 v6 时在这里加一段 if (parsed.version === 5) { ...改字段...; parsed.version = 6; } */
      function migrateSave(parsed) {
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null;
        if (parsed.version !== SAVE_VERSION) return null;
        if (!parsed.resources || !parsed.structures) return null;
        return parsed;
      }

      const num = (v, d = 0) => (typeof v === 'number' && isFinite(v) ? v : d);

      // 把 techs / evoPath 清洗成「合法的一条路」：删掉不认识的 id，按顺序重走一遍，
      // 跳过前置不满足或跟已选分岔冲突的节点
      function sanitizeEvoPath(rawTechs, rawPath) {
        const order = [];
        const seen = {};
        (Array.isArray(rawPath) ? rawPath : []).forEach((id) => {
          if (EVO_BY_ID[id] && rawTechs && rawTechs[id] && !seen[id]) { seen[id] = true; order.push(id); }
        });
        for (const n of EVO_NODES) {
          if (rawTechs && rawTechs[n.id] && !seen[n.id]) { seen[n.id] = true; order.push(n.id); }
        }
        const tmp = { techs: {}, evoPath: [] };
        let progress = true;
        const pending = order.slice();
        // 多轮：路径顺序乱了也能按前置关系补回来
        while (progress && pending.length) {
          progress = false;
          for (let i = 0; i < pending.length; i++) {
            const id = pending[i];
            if (isNodeAvailable(EVO_BY_ID[id], tmp, true)) {
              tmp.techs[id] = true;
              tmp.evoPath.push(id);
              pending.splice(i, 1);
              i--;
              progress = true;
            }
          }
        }
        if (pending.length) console.warn('[starfire] 存档里有走不通的进化节点，已丢弃：', pending.join(', '));
        return tmp;
      }

      function hydrateLoadedState(parsed) {
        const fresh = createDefaultState();
        state = Object.assign(fresh, parsed);
        state.version = SAVE_VERSION;
        state.resources = Object.assign(createDefaultState().resources, parsed.resources || {});
        for (const k of Object.keys(RESOURCES)) state.resources[k] = Math.max(0, num(state.resources[k]));
        state.structures = Object.assign(createDefaultState().structures, parsed.structures || {});
        for (const k of Object.keys(state.structures)) state.structures[k] = Math.max(0, Math.floor(num(state.structures[k])));
        state.resolvedCrises = {};
        Object.keys(parsed.resolvedCrises || {}).forEach((cid) => { if (CRISES[cid] && parsed.resolvedCrises[cid]) state.resolvedCrises[cid] = true; });
        state.geneAlloc = Object.assign(createDefaultState().geneAlloc, parsed.geneAlloc || {});
        state.traits = Object.assign(createDefaultState().traits, parsed.traits || {});

        // 进化路线：清洗后重算由节点解锁的资源
        const clean = sanitizeEvoPath(parsed.techs || {}, parsed.evoPath);
        state.techs = clean.techs;
        state.evoPath = clean.evoPath;
        state.unlockedRes = createDefaultState().unlockedRes;
        for (const id of state.evoPath) (EVO_BY_ID[id].unlockRes || []).forEach((r) => { state.unlockedRes[r] = true; });

        // 危机：只保留跟当前路线对得上的
        if (state.activeCrisis && (!CRISES[state.activeCrisis] || state.resolvedCrises[state.activeCrisis])) state.activeCrisis = null;
        if (state.activeCrisis && getPendingCrisis(state) !== state.activeCrisis) state.activeCrisis = null;

        state.queue = (Array.isArray(parsed.queue) ? parsed.queue : []).filter((q) =>
          q && ((q.kind === 'struct' && !!STRUCT_BY_ID[q.id]) || (q.kind === 'tech' && EVO_BY_ID[q.id] && !state.techs[q.id])));
        pruneRetiredQueueItems();
        if (!EVO_BY_ID[state.selectedTechId]) state.selectedTechId = 'lipid_vesicle';
        state.treeMode = state.treeMode === 'active' ? 'active' : 'all';
        state.logs = Array.isArray(parsed.logs) && parsed.logs.length ? parsed.logs.filter((l) => l && typeof l.text === 'string').slice(0, 80) : fresh.logs;
        if (!state.logs.length) state.logs = fresh.logs;

        state.ageMa = Math.min(4000, Math.max(0, num(state.ageMa, 4000)));
        if (![1, 2, 5].includes(state.speed)) state.speed = 1;
        state.seasonIdx = Math.max(0, Math.min(SEASONS.length - 1, Math.floor(num(state.seasonIdx))));
        state.seasonTimer = Math.max(0, num(state.seasonTimer));
        if (state.activeBuff && !(num(state.activeBuff.remainingSec) > 0)) state.activeBuff = null;
        if (!state.ecoEvent || !ECO_EVENT_BY_ID[state.ecoEvent.id] || !(num(state.ecoEvent.remainingSec) > 0)) {
          state.ecoEvent = null;
        } else {
          state.ecoEvent = { id: state.ecoEvent.id, remainingSec: Math.min(ECO_EVENT_DURATION, num(state.ecoEvent.remainingSec, ECO_EVENT_DURATION)) };
        }
        state.ecoEventCooldown = Math.max(10, Math.min(200, num(state.ecoEventCooldown, 115)));
        state.ecoHistory = Array.isArray(parsed.ecoHistory) ? parsed.ecoHistory.filter(id => !!ECO_EVENT_BY_ID[id]).slice(-12) : [];
        const rawMom = parsed.ecoMomentum && typeof parsed.ecoMomentum === 'object' ? parsed.ecoMomentum : {};
        state.ecoMomentum = {
          global:  Math.max(0, Math.min(ECO_MOMENTUM_CAPS.global,  num(rawMom.global))),
          cap:     Math.max(0, Math.min(ECO_MOMENTUM_CAPS.cap,     num(rawMom.cap))),
          rna:     Math.max(0, Math.min(ECO_MOMENTUM_CAPS.rna,     num(rawMom.rna))),
          dna:     Math.max(0, Math.min(ECO_MOMENTUM_CAPS.dna,     num(rawMom.dna))),
          protein: Math.max(0, Math.min(ECO_MOMENTUM_CAPS.protein, num(rawMom.protein))),
          atp:     Math.max(0, Math.min(ECO_MOMENTUM_CAPS.atp,     num(rawMom.atp))),
          biomass: Math.max(0, Math.min(ECO_MOMENTUM_CAPS.biomass, num(rawMom.biomass)))
        };
        if (state.ecoBuff && !(num(state.ecoBuff.remainingSec) > 0)) state.ecoBuff = null;
        if (!state.seenScenes || typeof state.seenScenes !== 'object') state.seenScenes = {};

        // 物种由路径终点决定：校验 inspectedSpeciesId / speciesFinalized / era0Result / habitat
        const leafSpId = getLeafSpeciesId(state);
        if (!state.inspectedSpeciesId || !getSpeciesDef(state.inspectedSpeciesId)) {
          state.inspectedSpeciesId = leafSpId || null;
        }
        state.selectedSpeciesId = leafSpId || state.inspectedSpeciesId || 'homo_sapiens';
        const validFilter = state.selectedGenusFilter === 'all' || state.selectedGenusFilter === 'reachable' || GENERA.some(g => g.id === state.selectedGenusFilter);
        if (!validFilter) state.selectedGenusFilter = 'all';

        const habValid = HABITAT_OPTIONS.some(h => h.id === state.selectedHabitatId);
        if (!habValid) {
          const fallbackHab = HABITAT_OPTIONS.some(h => h.id === state.traits.habitat)
            ? state.traits.habitat
            : (leafSpId ? getRecommendedHabitat(getSpeciesDef(leafSpId)) : 'valley');
          state.selectedHabitatId = fallbackHab;
        }
        state.traits.habitat = state.selectedHabitatId;

        if (state.speciesFinalized && leafSpId && state.speciesFinalized.speciesId === leafSpId) {
          state.era0Result = (parsed.era0Result && parsed.era0Result.speciesId === leafSpId)
            ? parsed.era0Result
            : buildEra0Result(state);
          if (!Array.isArray(state.speciesFinalized.traits) || !state.speciesFinalized.traits.length) {
            state.speciesFinalized = computeFinalizedSpec();
          }
        } else {
          state.speciesFinalized = null;
          state.era0Result = null;
        }

        treeSvgSignature = '';
        structGridSignature = '';
        retiredStructsSig = '';
        hoveredTarget = null;
        lastDefaultTipKey = '';
        document.getElementById('chkQueueMode').checked = !!state.queueMode;
        document.getElementById('btnPause').textContent = state.paused ? '继续' : '暂停';
        document.getElementById('btnSpeed').textContent = `${state.speed || 1}x`;

        // 有该触发但还没触发的危机（例如旧版本漏掉的）：静默补上
        if (!state.activeCrisis) {
          const pend = getPendingCrisis(state);
          if (pend) startCrisis(pend, true);
        }
        // 当前场景记为看过：刷新页面不会再播报一次里程碑、也不会闪屏
        markSceneSeen();

        // Settle offline progress if > 5s elapsed
        if (parsed.lastSavedAt && !state.paused) {
          const offlineSec = Math.min(7200, Math.max(0, (Date.now() - parsed.lastSavedAt) / 1000));
          if (offlineSec >= 5) {
            const rates = getRates();
            let gainedAny = false;
            for (const k of Object.keys(RESOURCES)) {
              if (rates[k] > 0) {
                const g = addResource(k, rates[k] * offlineSec);
                if (g >= 1) gainedAny = true;
              }
            }
            if (gainedAny) {
              addLog(`离线演化结算（${Math.round(offlineSec)} 秒）：种群持续代谢积累了生化资源。`, 'info');
            }
          }
        }
      }

      function saveGame() {
        try { localStorage.setItem(SAVE_KEY, encodeSave()); } catch (_) {}
      }

      function loadGame() {
        let hadLegacy = false;
        try {
          for (const k of LEGACY_KEYS) {
            if (localStorage.getItem(k)) { hadLegacy = true; localStorage.removeItem(k); }
          }
        } catch (_) {}
        try {
          const raw = localStorage.getItem(SAVE_KEY);
          if (raw) {
            const parsed = migrateSave(decodeSave(raw));
            if (parsed) { hydrateLoadedState(parsed); return; }
            hadLegacy = true;
          }
        } catch (err) {
          console.warn('[starfire] 读档失败，从头开始', err);
        }
        if (hadLegacy) addLog('旧版存档和新进化树不兼容，已从头开始。', 'info');
      }

      /* ---------------- 调试预设：window.__epochLoadStage('<name>') ----------------
       * 每个预设 = 一条进化路线（按顺序免费走过）+ 建筑 / 资源 / 危机 / 年代。
       * 路线经过 takeEvoNode，所以和真实游玩得到的状态完全一样（分岔锁定、解锁资源都对）。 */
      const CELL_PATH = ['lipid_vesicle', 'rna_translation', 'nucleic_replication', 'innate_immunity', 'motility'];
      const CELL_BASE_STRUCT = { membrane: 7, organelle: 7, ribosome: 5, nucleus: 4, lysosome: 2, flagellum: 3, mitochondria: 5 };
      const MID_RES = { rna: 920, dna: 520, protein: 420, atp: 380, biomass: 310 };
      const FULL_RES = { rna: 1650, dna: 1120, protein: 980, atp: 1180, biomass: 960 };

      // 按目标路线所在构造大阶自动填入「前代已固化基础 + 当前大阶合理等级」
      function buildPresetStructures(path, useFull = false, opts = {}) {
        const tmp = { techs: {}, evoPath: path.slice() };
        for (const id of path) tmp.techs[id] = true;
        const tierInfo = getActiveStructureTier(tmp);
        const k = getKingdom(tmp) || 'animal';
        const out = Object.assign({}, CELL_BASE_STRUCT);
        if (tierInfo.tier >= 2 && !opts.freshTier2) {
          const t2Realm = k === 'plant' ? 'plant_early' : (k === 'fungi' ? 'fungi_early' : 'animal_early');
          const t2Defs = STRUCTURES.filter(d => d.eraTier === 2 && d.realm === t2Realm);
          t2Defs.forEach((d, idx) => {
            out[d.id] = tierInfo.tier >= 3 ? (idx < 3 ? 4 : 3) : (idx < 3 ? 3 : 2);
          });
        }
        if (tierInfo.tier >= 3 && !opts.freshTier3) {
          const t3Defs = STRUCTURES.filter(d => d.eraTier === 3 && d.realm === tierInfo.realm);
          t3Defs.forEach((d, idx) => {
            out[d.id] = useFull ? (idx < 2 ? 4 : 3) : (idx < 2 ? 2 : 1);
          });
        }
        return out;
      }

      // 给定目标节点，自动反推完整前置路线、插入早期印记，并把沿途危机标为已渡过（排除正在测试的 activeCrisis）
      function buildPathPreset(targetId, opts = {}) {
        const baseChain = getPathToNode(targetId);
        const path = [];
        const imp1 = opts.imprint1 || (baseChain.includes('kingdom_fungi') ? 'silicate_wall' : 'fluid_membrane');
        const imp2 = opts.imprint2 || (baseChain.includes('kingdom_plant') ? 'chemosynthesis' : 'heterotrophy');
        for (const id of baseChain) {
          path.push(id);
          if (id === 'lipid_vesicle' && imp1 && !baseChain.includes(imp1)) path.push(imp1);
          if (id === 'rna_translation' && imp2 && !baseChain.includes(imp2)) path.push(imp2);
        }
        const resolvedSet = new Set(opts.resolved || []);
        for (const id of path) {
          const n = EVO_BY_ID[id];
          if (n && n.crisis && n.crisis !== opts.crisis) {
            resolvedSet.add(n.crisis);
            const cd = CRISES[n.crisis];
            if (cd && cd.requires) cd.requires.forEach(r => { if (r !== opts.crisis) resolvedSet.add(r); });
          }
        }
        if (opts.crisis && CRISES[opts.crisis] && CRISES[opts.crisis].requires) {
          CRISES[opts.crisis].requires.forEach(r => resolvedSet.add(r));
        }
        const targetNode = EVO_BY_ID[targetId];
        const useFull = opts.full || (targetNode && (targetNode.isLeaf || targetNode.tier >= 9));
        return {
          path,
          structures: opts.structures || buildPresetStructures(path, useFull, opts),
          resources: opts.resources || (useFull ? FULL_RES : MID_RES),
          resolved: [...resolvedSet],
          crisis: opts.crisis || null,
          ageMa: typeof opts.ageMa === 'number' ? opts.ageMa : (targetNode && typeof targetNode.ageMa === 'number' ? targetNode.ageMa : 400),
          setup: opts.setup
        };
      }

      const EPOCH_PRESETS = {
        prokaryote_shell: {
          path: ['lipid_vesicle', 'silicate_wall', 'rna_translation', 'nucleic_replication', 'motility'],
          structures: { membrane: 4, organelle: 4, ribosome: 3, flagellum: 2 },
          resources: { rna: 180, dna: 95, protein: 48 },
          ageMa: 3280
        },
        crisis_phage: {
          path: [...CELL_PATH, 'fluid_membrane', 'heterotrophy', 'eukaryote'],
          structures: { membrane: 5, organelle: 6, ribosome: 4, nucleus: 3, lysosome: 2, flagellum: 2, mitochondria: 3 },
          resources: { rna: 390, dna: 185, protein: 125 },
          crisis: 'oxidation', ageMa: 2410.5,
          setup: () => {
            spawnEncounter('phage', { x: 232, y: 123, silent: true, forced: true });
            predator.hp = 3; predator.maxHp = 3;
            vesicle.active = true; vesicle.x = 160; vesicle.y = 144;
          }
        },
        kingdom_fork: {
          path: [...CELL_PATH, 'fluid_membrane', 'chemosynthesis', 'eukaryote', 'aerobic_respiration'],
          structures: { membrane: 7, organelle: 7, ribosome: 5, nucleus: 4, lysosome: 3, flagellum: 3, mitochondria: 4 },
          resources: { rna: 600, dna: 320, protein: 240, atp: 120 },
          resolved: ['oxidation'], ageMa: 1850
        },
        cambrian_animal: buildPathPreset('multicellular', { ageMa: 565 }),
        snowball_colony: {
          path: [...CELL_PATH, 'silicate_wall', 'chemosynthesis', 'eukaryote', 'aerobic_respiration', 'kingdom_animal', 'multicellular'],
          structures: Object.assign({}, CELL_BASE_STRUCT, { ani_body: 3, ani_gut: 2, ani_gill: 2, ani_fin: 2, ani_defense: 1 }),
          resources: { rna: 780, dna: 410, protein: 320, atp: 290, biomass: 185 },
          resolved: ['oxidation'], crisis: 'snowball', ageMa: 715
        },
        plant_multicell: buildPathPreset('plant_multicell', { ageMa: 600 }),
        plant_land: buildPathPreset('plant_moss', { ageMa: 470 }),
        fungi_land: buildPathPreset('fungi_land', { ageMa: 460 }),

        // 中后期典型路线预设
        route_cephalopod: buildPathPreset('mol_cephalopod'),
        route_crustacean: buildPathPreset('arth_sea'),
        route_insect: buildPathPreset('arth_insect'),
        route_arachnid: buildPathPreset('arth_arachnid'),
        route_amphibian: buildPathPreset('tet_amphibian'),
        route_mammal: buildPathPreset('mammal'),
        route_reptile: buildPathPreset('sau_reptile'),
        route_dinosaur: buildPathPreset('sau_dinosaur'),
        route_pterosaur: buildPathPreset('sau_pterosaur'),
        route_kelp: buildPathPreset('kelp_float'),
        route_plant_land: buildPathPreset('plant_vascular'),
        route_fungi_land: buildPathPreset('fungi_woodrot'),

        // 路线危机专项验证预设
        crisis_ord_ice: buildPathPreset('mol_cephalopod', { crisis: 'ord_ice', ageMa: 445 }),
        crisis_anoxia: buildPathPreset('mol_skin', { crisis: 'anoxia', ageMa: 372 }),
        crisis_permian: buildPathPreset('mammal', { crisis: 'permian', ageMa: 252, full: true }),
        crisis_impact: buildPathPreset('bird', { crisis: 'impact', ageMa: 66, full: true }),
        crisis_impact_fungi: buildPathPreset('net_dark', { crisis: 'impact', ageMa: 66, full: true }),
        crisis_impact_ptero: buildPathPreset('ptero_glide', { crisis: 'impact', ageMa: 66, full: true })
      };

      // 自动为全部 23 个终点物种生成 leaf_<speciesId> 预设
      for (const n of EVO_NODES) {
        if (n.isLeaf && n.species) {
          EPOCH_PRESETS[`leaf_${n.species}`] = buildPathPreset(n.id, { full: true });
        }
      }
      EPOCH_PRESETS.cambrian_bilateral = EPOCH_PRESETS.cambrian_animal; // 旧名字兼容
      EPOCH_PRESETS.late_vertebrate = EPOCH_PRESETS.leaf_homo_sapiens;  // 旧名字兼容

      function applyEvoPreset(p) {
        const keep = state;
        state = createDefaultState();
        // 保留界面偏好和日志
        ['logs', 'speed', 'buyMult', 'queueMode', 'logFilter', 'selectedGenusFilter', 'treeMode'].forEach((k) => {
          if (keep[k] !== undefined) state[k] = keep[k];
        });
        state.paused = false;
        state.speciesFinalized = null;
        state.era0Result = null;
        treeSvgSignature = '';
        structGridSignature = '';
        retiredStructsSig = '';
        hoveredTarget = null;
        lastDefaultTipKey = '';
        hideFloatingTip(true);
        closeEcoEventModal();
        if (cellView.mode !== 'world') {
          cellView.mode = 'world';
          cellView.prog = 0;
          cellView.hoverId = null;
          syncCellViewOverlay();
        }
        for (const r of (p.resolved || [])) state.resolvedCrises[r] = true;
        for (const id of p.path) {
          if (!takeEvoNode(id, { free: true, silent: true })) console.warn('[starfire] 预设路线走不通：', id);
        }
        state.structures = Object.assign(createDefaultState().structures, p.structures || {});
        state.resources = Object.assign(createDefaultState().resources, p.resources || {});
        state.activeCrisis = null;
        if (p.crisis) startCrisis(p.crisis, true);
        if (typeof p.ageMa === 'number') state.ageMa = p.ageMa;

        const leafSpId = getLeafSpeciesId(state);
        if (leafSpId) {
          const sp = getSpeciesDef(leafSpId);
          state.inspectedSpeciesId = leafSpId;
          state.selectedSpeciesId = leafSpId;
          const recHab = getRecommendedHabitat(sp);
          state.selectedHabitatId = recHab;
          state.traits.habitat = recHab;
        } else {
          state.inspectedSpeciesId = null;
        }

        const nextAvail = EVO_NODES.find(x => isNodeAvailable(x));
        state.selectedTechId = nextAvail ? nextAvail.id : (state.evoPath[state.evoPath.length - 1] || 'lipid_vesicle');
        predator.active = false; predator.forced = false; predator.cooldown = 30;
        vesicle.active = false; vesicle.cooldown = 8;
        // 镜头回到全景（上一个预设可能放大过）
        panU = 208; panV = 117; camZoom = 1.0; camGlideTarget = null;
        if (typeof updateCamera3DTransform === 'function') updateCamera3DTransform();
        if (p.setup) p.setup();
        markSceneSeen();
      }

      // Deterministic visual verification presets
      window.__epochLoadStage = function (preset) {
        previewSpecies3D = false;
        if (EPOCH_PRESETS[preset]) {
          applyEvoPreset(EPOCH_PRESETS[preset]);
        } else if (preset && preset.startsWith('species_')) {
          const spId = preset.replace('species_', '');
          const leafKey = `leaf_${spId}`;
          if (!EPOCH_PRESETS[leafKey]) {
            console.warn('[starfire] 找不到物种预设：', preset);
            return false;
          }
          applyEvoPreset(EPOCH_PRESETS[leafKey]);
          switchTab('species');
          const hp = getHeroWorldPos();
          panU = hp.x; panV = hp.y; camZoom = 1.48;
          updateCamera3DTransform();
          renderPixelScene(performance.now(), 0.016);
          return true;
        } else {
          console.warn('[starfire] 没有这个预设：', preset, '可用：', Object.keys(EPOCH_PRESETS).join(', '), ', species_<id>');
          return false;
        }
        renderLogs();
        renderAllPanels(true);
        renderPixelScene(performance.now(), 0.016);
        return true;
      };
      window.__spawnEncounter = function (kindOrId) {
        const enc = spawnEncounter(kindOrId, { forced: true, silent: false });
        renderPixelScene(performance.now(), 0.016);
        return enc;
      };
      window.__epochPresets = Object.keys(EPOCH_PRESETS);
      // 调试 / 自动测试用的入口（控制台：__sf.state、__sf.evo()、__sf.scene()、__sf.progress() 等）
      window.__sf = {
        get state() { return state; },
        evo: () => getEvoStage(),
        scene: () => getSceneInfo(),
        path: () => getEvoPath(),
        progress: () => computeProgressPct(state),
        reachableSpecies: () => getReachableSpecies(state).map(s => s.id),
        crisis: () => (state.activeCrisis ? getCrisisDef(state.activeCrisis) : null),
        structTier: () => getActiveStructureTier(state, getEvoStage()),
        encounter: () => (predator.active ? Object.assign({}, predator, { def: getActiveEncounter() }) : null),
        spawnEncounter: (kindOrId) => window.__spawnEncounter(kindOrId),
        enterCellView: () => enterCellView(),
        exitCellView: () => exitCellView(),
        setSeason: (idx) => {
          state.seasonIdx = ((idx || 0) % SEASONS.length + SEASONS.length) % SEASONS.length;
          state.seasonTimer = 0;
          refreshFastUI();
          renderPixelScene(performance.now(), 0.016);
        },
        seasonProgress: () => getSeasonProgress(),
        triggerEcoEvent: (id) => triggerEcoEvent(id),
        openEcoEventModal: () => openEcoEventModal(),
        resolveEcoEvent: (choiceIdx) => resolveEcoEvent(choiceIdx),
        ecoEvent: () => state.ecoEvent,
        ecoEvents: ECO_EVENTS,
        finalize: () => finalizeSpecies(),
        exportSave: () => encodeSave(),
        decodeSave: (str) => decodeSave(str),
        switchTab: (tab) => switchTab(tab),
        globalMult: () => getGlobalMultiplier(),
        caps: () => getCaps(),
        rates: () => getRates(),
        maxQueue: () => getMaxQueue(),
        nodeCost: (id) => getNodeCost(EVO_BY_ID[id]),
        effectiveScale: (id) => (STRUCT_BY_ID[id] ? getEffectiveScale(STRUCT_BY_ID[id]) : null),
        nodes: EVO_NODES, groups: EVO_GROUPS, species: SPECIES_CATALOG, genera: GENERA, layouts: MAP_LAYOUTS, structures: STRUCTURES
      };

      function copyText(str) {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          return navigator.clipboard.writeText(str).catch(() => fallbackCopy(str));
        }
        return Promise.resolve(fallbackCopy(str));
      }

      function fallbackCopy(str) {
        const ta = document.createElement('textarea');
        ta.value = str;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand('copy'); } catch (_) {}
        ta.remove();
      }

      let toastTimer = null;
      function showToast(msg) {
        const el = document.getElementById('toast');
        el.textContent = msg;
        el.style.opacity = '1';
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { el.style.opacity = '0'; }, 2400);
      }

      function finalizeSpecies() {
        const leafSpId = getLeafSpeciesId();
        if (!leafSpId || isCrisisBlockingEvo()) return null;
        const era0 = buildEra0Result(state);
        const spec = computeFinalizedSpec();
        if (!era0 || !spec) return null;
        const firstTime = !state.speciesFinalized;
        state.era0Result = era0;
        state.speciesFinalized = spec;
        previewSpecies3D = false;
        AudioFX.chord();
        const hp = getHeroWorldPos();
        camGlideTarget = { u: hp.x, v: hp.y, zoom: 1.48 };
        if (firstTime) {
          const impText = era0.imprints.map(x => x.name).join('、');
          addLog(`🌟 智慧火种燃起！【${era0.speciesName}】（${era0.genusName} · ${era0.habitatName}）定型完成${impText ? `，携带印记：${impText}` : ''}。`, 'milestone');
        }
        saveGame();
        renderSpeciesPanel();
        renderSpeciesSummary();
        syncOrganism3DVoxels();
        openCeremonyModal(spec, era0);
        refreshFastUI();
        return era0;
      }

      function openCeremonyModal(spec, era0Arg) {
        const modal = document.getElementById('ceremonyModal');
        const era0 = era0Arg || state.era0Result || buildEra0Result(state);
        const sp = getSpeciesDef(spec.speciesId) || getActiveSpeciesDef();
        const kingdom = (era0 && era0.kingdom) || getKingdom() || 'animal';
        const isAquatic = !!(sp && (sp.move === 'swim' || sp.move === 'sessile_water'));
        const headline = kingdom === 'plant' || kingdom === 'fungi'
          ? `【${sp ? sp.name : spec.name}】觉醒古老智慧！`
          : (isAquatic ? `【${sp ? sp.name : spec.name}】在深海点亮智慧！` : `【${sp ? sp.name : spec.name}】点燃文明星火！`);
        document.getElementById('ceremonyTitle').textContent = headline;

        const bannerTag = document.getElementById('ceremonyBannerTag');
        if (bannerTag) {
          bannerTag.textContent = `第 0 时代圆满达成 · ${KINGDOM_NAMES[kingdom] || '生命'} · ${spec.genusName || ''}`;
        }

        const ceremonyAge = formatAgeMa(era0 ? era0.ageMa : state.ageMa, true);
        const crisisIds = (era0 && era0.crisesSurvived) || Object.keys(state.resolvedCrises || {}).filter(cid => state.resolvedCrises[cid]);
        const passed = crisisIds.map(cid => {
          const cd = getCrisisDef(cid);
          return cd ? cd.title : (CRISES[cid] && CRISES[cid].title);
        }).filter(Boolean);
        const pathLen = (era0 && era0.path ? era0.path.length : getEvoPath().length);
        const imprints = (era0 && era0.imprints) || getImprints().map(x => ({ name: x.node.name, earlyImprint: !!x.group.imprint, effectDesc: x.node.effectDesc }));

        document.getElementById('ceremonyDesc').textContent =
          `${passed.length ? '历尽' + passed.join('、') + '，' : ''}在 ${ceremonyAge} 定型为「${spec.name}」。复制下方存档码，即可把完整物种与进化印记带入石器时代。`;

        document.getElementById('ceremonyStats').innerHTML = `
          <div><div class="text-stone-500">觉醒年代</div><div class="mono font-bold text-teal-800 mt-0.5">${ceremonyAge}</div></div>
          <div><div class="text-stone-500">演化历程</div><div class="mono font-bold text-amber-800 mt-0.5">${pathLen} 个节点</div></div>
          <div><div class="text-stone-500">熬过灾难</div><div class="mono font-bold text-stone-800 mt-0.5" title="${passed.join('、') || '无'}">${passed.length} 次大危机</div></div>
        `;

        const impBox = document.getElementById('ceremonyImprints');
        if (impBox) {
          const impPills = imprints.length
            ? imprints.map(x => `<span class="inline-block px-2 py-0.5 rounded border text-xs ${x.earlyImprint ? 'bg-teal-50 text-teal-900 border-teal-300 font-semibold' : 'bg-white text-stone-800 border-stone-300'}" data-tip-title="${x.name}" data-tip-body="${x.effectDesc || '随物种遗传至下一时代的进化印记'}">${x.name}</span>`).join(' ')
            : '<span class="text-stone-500">无额外分岔印记</span>';
          const traitsLine = sp
            ? `<div class="text-stone-700 pt-1 border-t border-amber-200/80"><span class="font-bold text-stone-800">种族特质：</span><span class="text-emerald-900">+${sp.posTraits.map(t => t.name).join('、+')}</span> · <span class="text-rose-800">-${sp.negTrait.name}</span> · <span class="text-teal-900">${spec.habitatName || ''}</span></div>`
            : '';
          impBox.innerHTML = `
            <div class="font-bold text-amber-950">随物种带入石器时代的进化印记（${imprints.length} 项）</div>
            <div class="flex flex-wrap gap-1 mt-1">${impPills}</div>
            ${traitsLine}
          `;
        }

        document.getElementById('ceremonyFeedback').textContent = '';
        modal.classList.remove('hidden');
        modal.classList.add('flex');
      }

      function getAgeFloor() {
        let floor = -Infinity;
        for (const n of EVO_NODES) {
          if (typeof n.ageMa === 'number' && isNodeAvailable(n)) floor = Math.max(floor, n.ageMa);
        }
        const c = state.activeCrisis && getCrisisDef(state.activeCrisis);
        if (c && typeof c.ageMa === 'number') floor = Math.max(floor, c.ageMa - 20);
        // 没有下一步了（路线走到头 / 下个版本才开放）：时钟停在原地
        return floor === -Infinity ? state.ageMa : floor;
      }

      let rafId = null;
      let lastWallTime = Date.now();
      let uiAcc = 0;
      let histAcc = 0;
      let saveAcc = 0;

      function loop(nowMs) {
        // Real wall-clock delta so background tabs still progress accurately!
        const wallNow = Date.now();
        const rawElapsed = Math.max(0, (wallNow - lastWallTime) / 1000);
        lastWallTime = wallNow;
        const simDt = Math.min(30, rawElapsed); // Allow up to 30s catch-up per frame on tab return
        const animDt = Math.min(0.1, rawElapsed);

        if (!state.paused) {
          const dt = simDt * state.speed;
          // 年代时钟：自然往后走，但不越过「下一个可走节点 / 当前危机」的年代（只会变小，不会倒回去）
          const ageFloor = getAgeFloor();
          if (state.ageMa > ageFloor) state.ageMa = Math.max(ageFloor, state.ageMa - dt * 3.8);

          state.seasonTimer += dt;
          if (state.seasonTimer >= 40) {
            state.seasonTimer %= 40;
            state.seasonIdx = (state.seasonIdx + 1) % SEASONS.length;
            const sd = getSeasonDisplay(state.seasonIdx, getEvoStage(), getSceneInfo());
            addLog(`${sd.land ? '陆地气候' : '海流气候'}转换至「${sd.name}」：${sd.desc}。`, 'info');
          }

          const rates = getRates();
          for (const k of Object.keys(RESOURCES)) {
            if (rates[k] > 0) addResource(k, rates[k] * dt);
          }

          if (state.activeBuff && state.activeBuff.remainingSec > 0) {
            state.activeBuff.remainingSec -= dt;
            if (state.activeBuff.remainingSec <= 0) state.activeBuff = null;
          }
          tickEcoEvent(dt);

          updateViewportEntities(Math.min(0.25, dt));
          processQueue();

          histAcc += animDt;
          if (histAcc >= 0.9) {
            histAcc = 0;
            for (const k of Object.keys(RESOURCES)) {
              if (!state.unlockedRes[k]) continue;
              historySeries[k].push(state.resources[k] || 0);
              if (historySeries[k].length > 18) historySeries[k].shift();
            }
          }

          uiAcc += animDt;
          if (uiAcc >= 0.15) {
            uiAcc = 0;
            refreshFastUI();
          }

          saveAcc += animDt;
          if (saveAcc >= 10) {
            saveAcc = 0;
            saveGame();
          }
        }

        renderPixelScene(nowMs, animDt);
        rafId = requestAnimationFrame(loop);
      }

      /* =====================================================================
       * 9. EVENT LISTENERS & STICKY-KEY RESET PROTECTION
       * ===================================================================== */
      function syncMultHighlight() {
        const eff = getEffectiveMult();
        document.querySelectorAll('.mult-btn').forEach(b => {
          const v = b.getAttribute('data-mult');
          const match = (v === 'max' && eff === 'max') || Number(v) === eff;
          b.classList.toggle('bg-white', match);
          b.classList.toggle('text-teal-800', match);
          b.classList.toggle('font-bold', match);
          b.classList.toggle('shadow-2xs', match);
          b.classList.toggle('text-stone-600', !match);
        });
      }

      function clearHeldKeys() {
        holdQKey = false;
        if (heldModifierMult !== null) {
          heldModifierMult = null;
          syncMultHighlight();
          if (activeTab === 'evolve') renderEvolveGrid(false);
        }
      }

      function bindEvents() {
        window.addEventListener('keydown', (e) => {
          if (e.target && (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT')) return;
          if (e.key === 'Escape') {
            if (ecoEventModalOpen) { closeEcoEventModal(); return; }
            if (cellView.mode === 'cell') { exitCellView(); return; }
            if (stageExpanded) { setStageExpanded(false); return; }
          }
          if (e.key === 'q' || e.key === 'Q') holdQKey = true;
          const prev = heldModifierMult;
          if (e.altKey) heldModifierMult = 100;
          else if (e.shiftKey) heldModifierMult = 25;
          else if (e.ctrlKey || e.metaKey) heldModifierMult = 10;
          if (prev !== heldModifierMult) {
            syncMultHighlight();
            if (activeTab === 'evolve') renderEvolveGrid(false);
          }
        });

        window.addEventListener('keyup', (e) => {
          if (e.key === 'q' || e.key === 'Q') holdQKey = false;
          const prev = heldModifierMult;
          if (e.altKey) heldModifierMult = 100;
          else if (e.shiftKey) heldModifierMult = 25;
          else if (e.ctrlKey || e.metaKey) heldModifierMult = 10;
          else heldModifierMult = null;
          if (prev !== heldModifierMult) {
            syncMultHighlight();
            if (activeTab === 'evolve') renderEvolveGrid(false);
          }
        });

        // Prevent sticky Ctrl/Shift/Q when switching browser tabs or windows!
        window.addEventListener('blur', clearHeldKeys);
        document.addEventListener('visibilitychange', () => {
          if (document.hidden) clearHeldKeys();
        });

        const btnSynthRna = document.getElementById('btnSynthRna');
        const btnSynthDna = document.getElementById('btnSynthDna');
        btnSynthRna.addEventListener('click', () => clickRna());
        btnSynthRna.addEventListener('mouseenter', (e) => {
          hoveredTarget = { kind: 'manual', id: 'rna' };
          inspectManualAction('rna', e.clientX, e.clientY);
        });
        btnSynthRna.addEventListener('mouseleave', () => {
          if (hoveredTarget && hoveredTarget.kind === 'manual') hoveredTarget = null;
          hideFloatingTip();
        });
        btnSynthDna.addEventListener('click', () => clickDna());
        btnSynthDna.addEventListener('mouseenter', (e) => {
          hoveredTarget = { kind: 'manual', id: 'dna' };
          inspectManualAction('dna', e.clientX, e.clientY);
        });
        btnSynthDna.addEventListener('mouseleave', () => {
          if (hoveredTarget && hoveredTarget.kind === 'manual') hoveredTarget = null;
          hideFloatingTip();
        });
        document.getElementById('btnResolveCrisis').addEventListener('click', resolveActiveCrisis);

        // Prehistoric Eco-Events pill & modal listeners
        const btnEcoEvent = document.getElementById('btnEcoEvent');
        if (btnEcoEvent) btnEcoEvent.addEventListener('click', openEcoEventModal);
        const btnCloseEco = document.getElementById('btnCloseEcoEvent');
        if (btnCloseEco) btnCloseEco.addEventListener('click', closeEcoEventModal);
        const btnDeferEco = document.getElementById('btnDeferEcoEvent');
        if (btnDeferEco) btnDeferEco.addEventListener('click', closeEcoEventModal);
        const ecoModalEl = document.getElementById('ecoEventModal');
        if (ecoModalEl) {
          ecoModalEl.addEventListener('click', (e) => {
            if (e.target === ecoModalEl) closeEcoEventModal();
          });
        }
        const ecoChoicesEl = document.getElementById('ecoEventChoices');
        if (ecoChoicesEl) {
          ecoChoicesEl.addEventListener('click', (e) => {
            const btn = e.target.closest('[data-eco-choice]');
            if (!btn || btn.disabled) return;
            resolveEcoEvent(Number(btn.getAttribute('data-eco-choice')));
          });
        }

        // 2.5D Pixel Diorama Up/Down/Left/Right Drag-Panning + Wheel Zoom + Hit-Test Hover
        function applyPanDelta(dx, dy) {
          camGlideTarget = null;
          setFocusBtnHighlight(null);
          const rect = pxCanvas.getBoundingClientRect();
          const dpr = pxCanvas.width / Math.max(1, rect.width);
          const vt = getViewTransform();
          panU -= (dx * dpr) / vt.scale;
          panV -= (dy * dpr) / vt.scale;
          updateCamera3DTransform();
        }

        pxCanvas.addEventListener('mousedown', (e) => {
          isDraggingCam = true;
          dragMoved = false;
          dragStartX = e.clientX;
          dragStartY = e.clientY;
        });
        pxCanvas.addEventListener('mousemove', (e) => {
          if (isDraggingCam) { hideFloatingTip(true); return; }
          const { wx, wy } = screenClientToWorld(e.clientX, e.clientY);
          if (cellView.mode !== 'world') {
            if (cellView.mode === 'cell') {
              const ch = hitTestCell(wx, wy);
              cellView.hoverId = ch;
              if (ch) {
                hoveredTarget = { kind: 'cellpart', id: ch };
                inspectCellPart(ch, e.clientX, e.clientY);
              }
              pxCanvas.style.cursor = (ch && ch !== 'water' && ch !== 'cytoplasm') ? 'pointer' : '';
            } else {
              pxCanvas.style.cursor = '';
            }
            return;
          }
          const hit = hitTestPixelWorld(wx, wy);
          if (hit) {
            hoveredLandmarkAction = hit;
            hoveredTarget = { kind: 'landmark', id: hit };
            inspectLandmark(hit, e.clientX, e.clientY);
            pxCanvas.style.cursor = 'pointer';
            return;
          }
          hoveredLandmarkAction = null;
          if (hoveredTarget && hoveredTarget.kind === 'landmark') hoveredTarget = null;
          hideFloatingTip();
          pxCanvas.style.cursor = '';
        });
        pxCanvas.addEventListener('mouseleave', () => {
          hoveredLandmarkAction = null;
          cellView.hoverId = null;
          if (hoveredTarget && (hoveredTarget.kind === 'landmark' || hoveredTarget.kind === 'cellpart')) hoveredTarget = null;
          hideFloatingTip();
          pxCanvas.style.cursor = '';
        });

        window.addEventListener('mousemove', (e) => {
          if (!isDraggingCam) return;
          const dx = e.clientX - dragStartX;
          const dy = e.clientY - dragStartY;
          if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragMoved = true;
          if (dragMoved) {
            applyPanDelta(dx, dy);
            dragStartX = e.clientX;
            dragStartY = e.clientY;
          }
        });
        window.addEventListener('mouseup', () => { isDraggingCam = false; });

        pxCanvas.addEventListener('touchstart', (e) => {
          if (e.touches.length !== 1) return;
          isDraggingCam = true;
          dragMoved = false;
          dragStartX = e.touches[0].clientX;
          dragStartY = e.touches[0].clientY;
        }, { passive: true });
        pxCanvas.addEventListener('touchmove', (e) => {
          if (!isDraggingCam || e.touches.length !== 1) return;
          const dx = e.touches[0].clientX - dragStartX;
          const dy = e.touches[0].clientY - dragStartY;
          if (Math.abs(dx) > 6 || Math.abs(dy) > 6) dragMoved = true;
          if (dragMoved) {
            applyPanDelta(dx, dy);
            dragStartX = e.touches[0].clientX;
            dragStartY = e.touches[0].clientY;
          }
        }, { passive: true });
        pxCanvas.addEventListener('touchend', () => { isDraggingCam = false; }, { passive: true });

        pxCanvas.addEventListener('wheel', (e) => {
          e.preventDefault();
          if (cellView.mode === 'enter' || cellView.mode === 'exit') return;
          // 细胞内部已缩到最小时继续滚轮缩小 → 返回海洋
          if (cellView.mode === 'cell' && e.deltaY > 0 && camZoom <= 1.001) { exitCellView(); return; }
          // 海洋里放到最大后对着主角继续放大 → 钻进细胞
          if (cellView.mode === 'world' && e.deltaY < 0 && camZoom >= 2.249) {
            const wp = screenClientToWorld(e.clientX, e.clientY);
            if (hitTestPixelWorld(wp.wx, wp.wy) === 'cell') { enterCellView(); return; }
          }
          camGlideTarget = null;
          camZoom = Math.max(1.0, Math.min(2.25, camZoom - e.deltaY * 0.0012));
          updateCamera3DTransform();
        }, { passive: false });

        function setFocusBtnHighlight(activeKey) {
          document.querySelectorAll('.cam-focus-btn').forEach(b => {
            const on = b.getAttribute('data-camfocus') === activeKey;
            b.className = 'cam-focus-btn px-1.5 py-0.2 rounded transition ' +
              (on ? 'bg-teal-700 text-white font-semibold' : 'text-stone-700 hover:bg-amber-100');
          });
        }

        document.getElementById('camFocusBar').addEventListener('click', (e) => {
          const btn = e.target.closest('[data-camfocus]');
          if (!btn) return;
          e.stopPropagation();
          if (cellView.mode !== 'world') {
            if (cellView.mode === 'cell') exitCellView();
            return;
          }
          const key = btn.getAttribute('data-camfocus');
          setFocusBtnHighlight(key);
          if (key === 'all') {
            camGlideTarget = { u: 208, v: 117, zoom: 1.00 };
            return;
          }
          let wt = null;
          if (key === 'cell') {
            const hp = getHeroWorldPos();
            wt = { u: hp.x, v: hp.y, zoom: 1.62, lm: 'cell' };
          } else {
            // 镜头按钮 → 地标 role；目标点来自地图布局 landmark.focus
            const role = CAM_FOCUS_ROLE[key];
            const lm = role ? getLandmark(role) : null;
            if (lm) {
              const c = landmarkCenter(lm);
              const f = lm.focus || [c.x, c.y, 1.6];
              wt = { u: f[0], v: f[1], zoom: f[2] || 1.6, lm: LANDMARK_ACTION[role] };
            }
          }
          if (!wt) return;
          camGlideTarget = { u: wt.u, v: wt.v, zoom: wt.zoom };
          hoveredTarget = { kind: 'landmark', id: wt.lm };
          inspectLandmark(wt.lm, undefined, undefined, true);
        });

        pxCanvas.addEventListener('click', handlePixelCanvasClick);
        const btnCycleEp = document.getElementById('btnCycleSceneEpoch');
        if (btnCycleEp) {
          btnCycleEp.addEventListener('click', (e) => {
            sceneEpochOverride = (sceneEpochOverride + 1) % (PREVIEW_SCENES.length + 1);
            const pk = sceneEpochOverride > 0 ? PREVIEW_SCENES[sceneEpochOverride - 1] : null;
            if (pk) ensureMapImage(pk);
            const plabel = pk && SCENE_MAPS[pk] ? SCENE_MAPS[pk].label.split('·').pop().trim() : '';
            e.target.textContent = pk ? `预览: ${sceneEpochOverride}·${plabel}` : '环境: 实时';
            AudioFX.tap(520 + sceneEpochOverride * 35, 0.04, 'triangle', 0.03);
            renderPixelScene(performance.now(), 0.016);
          });
        }
        document.getElementById('btnToggleBadges').addEventListener('click', (e) => {
          badgesVisible = !badgesVisible;
          e.target.textContent = badgesVisible ? '标签: 开' : '标签: 关';
          renderPixelScene(performance.now(), 0.016);
        });

        function setStageExpanded(on) {
          stageExpanded = !!on;
          const wrap = document.getElementById('stageWrap');
          const btn = document.getElementById('btnExpandStage');
          wrap.classList.toggle('is-expanded', stageExpanded);
          btn.textContent = stageExpanded ? '退出大屏' : '大屏视窗';
          requestAnimationFrame(() => {
            resizeScene3D();
            renderPixelScene(performance.now(), 0.016);
          });
        }
        document.getElementById('btnExpandStage').addEventListener('click', () => setStageExpanded(!stageExpanded));

        document.getElementById('btnResetCam').addEventListener('click', () => {
          setFocusBtnHighlight('all');
          camGlideTarget = { u: 208, v: 117, zoom: 1.0 };
        });
        window.addEventListener('resize', resizeScene3D);
        if (window.ResizeObserver) {
          let lastWrapW = 0;
          new ResizeObserver(() => {
            const wEl = document.getElementById('stageWrap');
            const w = wEl ? wEl.clientWidth : 0;
            if (Math.abs(w - lastWrapW) < 1) return;
            lastWrapW = w;
            resizeScene3D();
          }).observe(document.getElementById('stageWrap'));
        }
        document.getElementById('btnExitCellView').addEventListener('click', (e) => {
          e.stopPropagation();
          exitCellView();
        });

        function clearDynamicHover(rel) {
          hoveredTarget = null;
          if (rel && rel.closest && rel.closest('[data-tip-title], [data-tip-body]')) return;
          hideFloatingTip();
        }

        const panelEvolve = document.getElementById('panelEvolve');
        const EVOLVE_HOVER_SEL = '[data-struct], [data-ghost-struct], [data-retired-struct], [data-quicktech]';
        panelEvolve.addEventListener('click', (e) => {
          const jumpBtn = e.target.closest('[data-jump-tab]');
          if (jumpBtn) {
            AudioFX.tap(540, 0.04, 'triangle', 0.035);
            switchTab(jumpBtn.getAttribute('data-jump-tab'));
            return;
          }
          const sBtn = e.target.closest('[data-struct]');
          if (sBtn) { handleStructureAction(sBtn.getAttribute('data-struct'), false); return; }
          const tBtn = e.target.closest('[data-quicktech]');
          if (tBtn) { handleTechAction(tBtn.getAttribute('data-quicktech'), false); }
        });

        panelEvolve.addEventListener('mouseover', (e) => {
          const sBtn = e.target.closest('[data-struct]');
          if (sBtn) {
            hoveredTarget = { kind: 'struct', id: sBtn.getAttribute('data-struct') };
            inspectStructure(hoveredTarget.id, null, e.clientX, e.clientY);
            return;
          }
          const gBtn = e.target.closest('[data-ghost-struct]');
          if (gBtn) {
            hoveredTarget = { kind: 'ghost-struct', id: gBtn.getAttribute('data-ghost-struct') };
            inspectStructure(hoveredTarget.id, { ghost: true }, e.clientX, e.clientY);
            return;
          }
          const rBtn = e.target.closest('[data-retired-struct]');
          if (rBtn) {
            hoveredTarget = { kind: 'retired-struct', id: rBtn.getAttribute('data-retired-struct') };
            inspectStructure(hoveredTarget.id, null, e.clientX, e.clientY);
            return;
          }
          const tBtn = e.target.closest('[data-quicktech]');
          if (tBtn) {
            hoveredTarget = { kind: 'tech', id: tBtn.getAttribute('data-quicktech') };
            inspectTech(hoveredTarget.id, e.clientX, e.clientY);
          }
        });
        panelEvolve.addEventListener('mouseout', (e) => {
          const src = e.target.closest(EVOLVE_HOVER_SEL);
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest(EVOLVE_HOVER_SEL)) return;
          clearDynamicHover(rel);
        });
        panelEvolve.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        const mutationList = document.getElementById('mutationTiersList');
        mutationList.addEventListener('click', (e) => {
          const btn = e.target.closest('[data-mut-tier]');
          if (!btn || btn.disabled || btn.getAttribute('aria-disabled') === 'true') return;
          chooseMutation(btn.getAttribute('data-mut-tier'), btn.getAttribute('data-mut-opt'));
        });
        mutationList.addEventListener('mouseover', (e) => {
          const btn = e.target.closest('[data-mut-opt]');
          if (!btn) return;
          const optId = btn.getAttribute('data-mut-opt');
          hoveredTarget = { kind: 'tech', id: optId };
          inspectTech(optId, e.clientX, e.clientY);
        });
        mutationList.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-mut-opt]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-mut-opt]')) return;
          clearDynamicHover(rel);
        });
        mutationList.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        const resList = document.getElementById('resourceList');
        resList.addEventListener('mouseover', (e) => {
          const row = e.target.closest('[data-hover-res]');
          if (!row) return;
          hoveredTarget = { kind: 'res', id: row.getAttribute('data-hover-res') };
          inspectResource(hoveredTarget.id, e.clientX, e.clientY);
        });
        resList.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-hover-res]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-hover-res]')) return;
          clearDynamicHover(rel);
        });
        resList.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        const geneList = document.getElementById('geneChannelsList');
        geneList.addEventListener('click', (e) => {
          const inc = e.target.closest('[data-gene-inc]');
          if (inc) { adjustGene(inc.getAttribute('data-gene-inc'), 1); return; }
          const dec = e.target.closest('[data-gene-dec]');
          if (dec) { adjustGene(dec.getAttribute('data-gene-dec'), -1); }
        });
        geneList.addEventListener('mouseover', (e) => {
          const card = e.target.closest('[data-gene-channel]');
          if (!card) return;
          const chId = card.getAttribute('data-gene-channel');
          hoveredTarget = { kind: 'gene', id: chId };
          inspectGene(chId, e.clientX, e.clientY);
        });
        geneList.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-gene-channel]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-gene-channel]')) return;
          clearDynamicHover(rel);
        });
        geneList.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        // 路线图：拖拽平移 + 模式切换 + 定位进度 + 节点点选/直接演化
        let treePanActive = false;
        let treeDragged = false;
        let treePanStartX = 0, treePanStartY = 0;
        let treePanScrollL = 0, treePanScrollT = 0;
        const treeVp = document.getElementById('treeViewport');
        if (treeVp) {
          treeVp.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            treePanActive = true;
            treeDragged = false;
            treePanStartX = e.clientX;
            treePanStartY = e.clientY;
            treePanScrollL = treeVp.scrollLeft;
            treePanScrollT = treeVp.scrollTop;
          });
          window.addEventListener('mousemove', (e) => {
            if (!treePanActive) return;
            const dx = e.clientX - treePanStartX;
            const dy = e.clientY - treePanStartY;
            if (Math.abs(dx) > 5 || Math.abs(dy) > 5) treeDragged = true;
            if (treeDragged) {
              treeVp.scrollLeft = treePanScrollL - dx;
              treeVp.scrollTop = treePanScrollT - dy;
            }
          });
          window.addEventListener('mouseup', () => {
            treePanActive = false;
            if (treeDragged) setTimeout(() => { treeDragged = false; }, 0);
          });
        }

        document.querySelectorAll('.tree-mode-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            state.treeMode = btn.getAttribute('data-tree-mode') === 'active' ? 'active' : 'all';
            treeSvgSignature = '';
            AudioFX.tap(480, 0.035, 'triangle', 0.03);
            renderTechTree(false);
            requestAnimationFrame(() => focusTreeCurrentNode());
          });
        });
        const btnFocusTree = document.getElementById('btnTreeFocusCurrent');
        if (btnFocusTree) {
          btnFocusTree.addEventListener('click', () => {
            AudioFX.tap(520, 0.035, 'triangle', 0.03);
            focusTreeCurrentNode();
          });
        }

        const techTreeSvg = document.getElementById('techTreeSvg');
        techTreeSvg.addEventListener('click', (e) => {
          if (treeDragged) return;
          const g = e.target.closest('[data-tech]');
          if (!g) return;
          const id = g.getAttribute('data-tech');
          if (state.selectedTechId === id && isNodeAvailable(EVO_BY_ID[id])) {
            handleTechAction(id, false);
          } else {
            state.selectedTechId = id;
            hoveredTarget = { kind: 'tech', id };
            inspectTech(id, e.clientX, e.clientY);
            AudioFX.tap(500, 0.035, 'triangle', 0.03);
            renderTechTree(false);
          }
        });
        techTreeSvg.addEventListener('mouseover', (e) => {
          const g = e.target.closest('[data-tech]');
          if (!g) return;
          const id = g.getAttribute('data-tech');
          hoveredTarget = { kind: 'tech', id };
          inspectTech(id, e.clientX, e.clientY);
        });
        techTreeSvg.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-tech]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-tech]')) return;
          clearDynamicHover(rel);
        });
        techTreeSvg.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        document.getElementById('btnResearchSelected').addEventListener('click', () => {
          if (state.selectedTechId) handleTechAction(state.selectedTechId, false);
        });

        document.getElementById('genusFilterBar').addEventListener('click', (e) => {
          const btn = e.target.closest('[data-genus-filter]');
          if (!btn) return;
          state.selectedGenusFilter = btn.getAttribute('data-genus-filter');
          AudioFX.tap(480, 0.035, 'triangle', 0.03);
          renderSpeciesPanel();
        });

        // 路线展望页点击任意物种卡：仅查看该物种信息与路线状态，不切换类群加成（物种由进化路径决定）
        const spCardsGrid = document.getElementById('speciesCardsGrid');
        spCardsGrid.addEventListener('click', (e) => {
          const card = e.target.closest('[data-select-species]');
          if (!card) return;
          const spId = card.getAttribute('data-select-species');
          const sp = getSpeciesDef(spId);
          if (!sp) return;
          state.inspectedSpeciesId = spId;
          AudioFX.tap(560, 0.04, 'triangle', 0.035);
          hoveredTarget = { kind: 'species', id: spId };
          inspectSpecies(spId, e.clientX, e.clientY);
          if (previewSpecies3D) {
            const hp = getHeroWorldPos();
            camGlideTarget = { u: hp.x, v: hp.y, zoom: 1.52 };
          }
          renderSpeciesPanel();
          syncOrganism3DVoxels();
        });
        spCardsGrid.addEventListener('mouseover', (e) => {
          const card = e.target.closest('[data-select-species]');
          if (!card) return;
          const spId = card.getAttribute('data-select-species');
          hoveredTarget = { kind: 'species', id: spId };
          inspectSpecies(spId, e.clientX, e.clientY);
        });
        spCardsGrid.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-select-species]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-select-species]')) return;
          clearDynamicHover(rel);
        });
        spCardsGrid.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        document.getElementById('btnPreviewSpecies3D').addEventListener('click', () => {
          previewSpecies3D = !previewSpecies3D;
          AudioFX.tap(previewSpecies3D ? 640 : 440, 0.05, 'triangle', 0.038);
          if (previewSpecies3D) {
            setFocusBtnHighlight('cell');
            { const hp = getHeroWorldPos(); camGlideTarget = { u: hp.x, v: hp.y, zoom: 1.52 }; }
          } else {
            setFocusBtnHighlight('all');
            camGlideTarget = { u: 208, v: 117, zoom: 1.0 };
          }
          renderSpeciesPanel();
          syncOrganism3DVoxels();
        });

        document.getElementById('btnExitSpeciesPreview').addEventListener('click', (e) => {
          e.stopPropagation();
          previewSpecies3D = false;
          setFocusBtnHighlight('all');
          camGlideTarget = { u: 208, v: 117, zoom: 1.0 };
          renderSpeciesPanel();
          syncOrganism3DVoxels();
        });

        const traitBox = document.getElementById('traitChoicesContainer');
        traitBox.addEventListener('click', (e) => {
          const btn = e.target.closest('[data-trait-group]');
          if (!btn) return;
          const val = btn.getAttribute('data-trait-id');
          state.selectedHabitatId = val;
          state.traits[btn.getAttribute('data-trait-group')] = val;
          if (state.speciesFinalized && getLeafSpeciesId()) {
            state.era0Result = buildEra0Result(state);
            state.speciesFinalized = computeFinalizedSpec();
            saveGame();
            renderSpeciesSummary();
          }
          AudioFX.tap(540, 0.045, 'triangle', 0.035);
          renderSpeciesPanel();
          refreshFastUI();
          hoveredTarget = { kind: 'habitat', id: val };
          inspectHabitat(val, e.clientX, e.clientY);
        });
        traitBox.addEventListener('mouseover', (e) => {
          const btn = e.target.closest('[data-trait-group="habitat"]');
          if (!btn) return;
          const habId = btn.getAttribute('data-trait-id');
          hoveredTarget = { kind: 'habitat', id: habId };
          inspectHabitat(habId, e.clientX, e.clientY);
        });
        traitBox.addEventListener('mouseout', (e) => {
          const src = e.target.closest('[data-trait-group="habitat"]');
          if (!src) return;
          const rel = e.relatedTarget;
          if (rel && rel.closest && rel.closest('[data-trait-group="habitat"]')) return;
          clearDynamicHover(rel);
        });
        traitBox.addEventListener('mouseleave', (e) => clearDynamicHover(e.relatedTarget));

        document.getElementById('btnFinalizeSpecies').addEventListener('click', () => {
          if (!getLeafSpeciesId() || isCrisisBlockingEvo()) return;
          setFocusBtnHighlight('cell');
          finalizeSpecies();
        });

        document.getElementById('chkQueueMode').addEventListener('change', (e) => {
          state.queueMode = e.target.checked;
        });
        document.getElementById('queueList').addEventListener('click', (e) => {
          const rm = e.target.closest('[data-qremove]');
          if (!rm) return;
          state.queue.splice(Number(rm.getAttribute('data-qremove')), 1);
          renderQueue();
        });

        document.querySelectorAll('.evolve-tab').forEach(btn => {
          btn.addEventListener('click', () => {
            switchTab(btn.getAttribute('data-tab'));
          });
        });

        document.querySelectorAll('.mult-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            const v = btn.getAttribute('data-mult');
            state.buyMult = v === 'max' ? 'max' : Number(v);
            syncMultHighlight();
            renderEvolveGrid(false);
          });
        });

        document.querySelectorAll('.log-filter-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            state.logFilter = btn.getAttribute('data-logfilter');
            document.querySelectorAll('.log-filter-btn').forEach(b => {
              b.classList.remove('bg-teal-700', 'text-white');
              b.classList.add('text-stone-600');
            });
            btn.classList.add('bg-teal-700', 'text-white');
            btn.classList.remove('text-stone-600');
            renderLogs();
          });
        });

        document.getElementById('btnPause').addEventListener('click', (e) => {
          state.paused = !state.paused;
          e.target.textContent = state.paused ? '继续' : '暂停';
          showToast(state.paused ? '演化已暂停' : '演化继续');
        });

        const speeds = [1, 2, 5];
        document.getElementById('btnSpeed').addEventListener('click', (e) => {
          state.speed = speeds[(speeds.indexOf(state.speed) + 1) % speeds.length];
          e.target.textContent = `${state.speed}x`;
        });

        document.getElementById('btnMute').addEventListener('click', (e) => {
          AudioFX.muted = !AudioFX.muted;
          e.target.textContent = AudioFX.muted ? '音效: 关' : '音效: 开';
        });

        const saveModal = document.getElementById('saveModal');
        document.getElementById('btnSaveModal').addEventListener('click', () => {
          saveGame();
          document.getElementById('saveStringBox').value = encodeSave();
          document.getElementById('saveFeedback').textContent = '';
          saveModal.classList.remove('hidden');
          saveModal.classList.add('flex');
        });
        document.getElementById('btnCloseSaveModal').addEventListener('click', () => {
          saveModal.classList.add('hidden');
          saveModal.classList.remove('flex');
        });
        document.getElementById('btnExportSave').addEventListener('click', () => {
          const s = encodeSave();
          document.getElementById('saveStringBox').value = s;
          copyText(s).then(() => {
            document.getElementById('saveFeedback').textContent = '存档码已复制到剪贴板！';
          });
        });
        document.getElementById('btnImportSave').addEventListener('click', () => {
          try {
            const parsed = decodeSave(document.getElementById('saveStringBox').value);
            if (!parsed || !parsed.resources) throw new Error('bad');
            hydrateLoadedState(parsed);
            saveGame();
            syncMultHighlight();
            renderLogs();
            renderAllPanels(true);
            document.getElementById('saveFeedback').textContent = '存档导入成功！';
          } catch (_) {
            document.getElementById('saveFeedback').textContent = '存档码无效，请核对后重试。';
          }
        });

        let confirmReset = false;
        document.getElementById('btnHardReset').addEventListener('click', (e) => {
          if (!confirmReset) {
            confirmReset = true;
            e.target.textContent = '再点一次确认清空';
            setTimeout(() => {
              confirmReset = false;
              e.target.textContent = '清空重置';
            }, 3500);
            return;
          }
          confirmReset = false;
          e.target.textContent = '清空重置';
          closeEcoEventModal();
          hideFloatingTip(true);
          visualSeasonProg = null;
          state = createDefaultState();
          treeSvgSignature = '';
          structGridSignature = '';
          retiredStructsSig = '';
          hoveredTarget = null;
          lastDefaultTipKey = '';
          predator.active = false;
          predator.forced = false;
          vesicle.active = false;
          if (cellView.mode !== 'world') {
            cellView.mode = 'world';
            cellView.prog = 0;
            cellView.hoverId = null;
            syncCellViewOverlay();
          }
          try {
            localStorage.removeItem(SAVE_KEY);
            LEGACY_KEYS.forEach(k => localStorage.removeItem(k));
          } catch (_) {}
          previewSpecies3D = false;
          document.getElementById('chkQueueMode').checked = false;
          document.getElementById('btnPause').textContent = '暂停';
          document.getElementById('btnSpeed').textContent = '1x';
          syncMultHighlight();
          renderLogs();
          renderAllPanels(true);
          saveModal.classList.add('hidden');
          saveModal.classList.remove('flex');
          showToast('已重置史前演化进度');
        });

        document.getElementById('btnContinueSandbox').addEventListener('click', () => {
          const m = document.getElementById('ceremonyModal');
          m.classList.add('hidden');
          m.classList.remove('flex');
        });
        document.getElementById('btnCopyEraSeed').addEventListener('click', () => {
          copyText(encodeSave()).then(() => {
            document.getElementById('ceremonyFeedback').textContent = '物种档案码已复制！随时可进入石器时代。';
          });
        });
        const btnEnterStone = document.getElementById('btnEnterStoneAge');
        if (btnEnterStone) {
          btnEnterStone.addEventListener('click', () => {
            const handoff = state.era0Result || buildEra0Result(state);
            if (handoff) state.era0Result = handoff;
            saveGame();
            try {
              if (handoff) localStorage.setItem('starfire_era0_handoff', JSON.stringify(handoff));
            } catch (_) {}
            window.location.href = './civ.html?from=era0&v=52';
          });
        }
      }

      function switchTab(tabName) {
        if (!['evolve', 'mutations', 'dna', 'tree', 'species'].includes(tabName)) return;
        activeTab = tabName;
        hoveredTarget = null;
        hideFloatingTip(true);
        document.querySelectorAll('.evolve-tab').forEach(b => {
          b.classList.toggle('active', b.getAttribute('data-tab') === activeTab);
        });
        document.getElementById('panelEvolve').classList.toggle('hidden', activeTab !== 'evolve');
        document.getElementById('panelMutations').classList.toggle('hidden', activeTab !== 'mutations');
        document.getElementById('panelDna').classList.toggle('hidden', activeTab !== 'dna');
        document.getElementById('panelTree').classList.toggle('hidden', activeTab !== 'tree');
        document.getElementById('panelTree').classList.toggle('flex', activeTab === 'tree');
        document.getElementById('panelSpecies').classList.toggle('hidden', activeTab !== 'species');

        if (activeTab === 'tree') {
          const curSel = EVO_BY_ID[state.selectedTechId];
          if (!curSel || state.techs[curSel.id] || isNodeLocked(curSel)) {
            const nextAvail = EVO_NODES.find(t => isNodeAvailable(t));
            if (nextAvail) state.selectedTechId = nextAvail.id;
          }
          treeSvgSignature = '';
        }
        renderAllPanels(true);
        if (activeTab === 'tree') {
          requestAnimationFrame(() => focusTreeCurrentNode());
        }
      }

      // 开发自检：进化表 / 场景表 / 23 物种表写错时在控制台提示（不影响游戏）
      function validateEvoData() {
        const warn = (...a) => console.warn('[starfire] 进化数据：', ...a);
        const nodeIds = new Set();
        const leafSpeciesIds = new Set();
        for (const n of EVO_NODES) {
          if (nodeIds.has(n.id)) warn(`重复节点 id：${n.id}`);
          nodeIds.add(n.id);
          for (const p of [...(n.prereqs || []), ...(n.prereqAny || [])]) if (!EVO_BY_ID[p]) warn(`${n.id} 的前置 ${p} 不存在`);
          if (n.parent && !EVO_BY_ID[n.parent]) warn(`${n.id} 的 parent ${n.parent} 不存在`);
          if (n.group && !EVO_GROUPS[n.group]) warn(`${n.id} 的分岔组 ${n.group} 不存在`);
          if (n.scene && !SCENE_MAPS[n.scene]) warn(`${n.id} 的场景 ${n.scene} 没登记在 SCENE_MAPS`);
          if (n.crisis && !CRISES[n.crisis]) warn(`${n.id} 的危机 ${n.crisis} 不存在`);
          if (n.stage && STAGE_RANK[n.stage] == null) warn(`${n.id} 的 stage ${n.stage} 不在 STAGE_RANK`);
          if (!n.cost || typeof n.cost !== 'object') warn(`${n.id} 缺少 cost`);
          const isImprintNode = !!(n.group && EVO_GROUPS[n.group] && EVO_GROUPS[n.group].imprint);
          if (!isImprintNode && (typeof n.ageMa !== 'number' || !isFinite(n.ageMa))) warn(`${n.id} 缺少有效 ageMa`);
          if (n.kind === 'fork' && (!n.pros || !n.cons)) warn(`${n.id} 分岔缺少 pros/cons`);
          if (n.isLeaf) {
            if (!n.species || !getSpeciesDef(n.species)) warn(`终点节点 ${n.id} 指向无效物种 ${n.species}`);
            else leafSpeciesIds.add(n.species);
          }
          for (const k of Object.keys(n.effects || {})) if (!EFFECT_RULES[k]) warn(`${n.id} 的效果 ${k} 没有合并规则`);
        }
        const genusIds = new Set(GENERA.map(g => g.id));
        const spIds = new Set();
        for (const sp of SPECIES_CATALOG) {
          if (spIds.has(sp.id)) warn(`重复物种 id：${sp.id}`);
          spIds.add(sp.id);
          if (!genusIds.has(sp.genusId)) warn(`物种 ${sp.id} 的类群 ${sp.genusId} 不存在`);
          if (!LEAF_BY_SPECIES[sp.id] || !leafSpeciesIds.has(sp.id)) warn(`物种 ${sp.id} 没有对应的终点进化节点`);
        }
        for (const c of Object.values(CRISES)) if (c.scene && !SCENE_MAPS[c.scene]) warn(`危机 ${c.id} 的场景 ${c.scene} 没登记`);
      }

      window.onload = function () {
        validateEvoData();
        loadGame();
        initVoxelScene3D();
        bindEvents();
        syncMultHighlight();
        renderLogs();
        renderAllPanels(true);
        if (rafId) cancelAnimationFrame(rafId);
        lastWallTime = Date.now();
        rafId = requestAnimationFrame(loop);
      };
    })();
