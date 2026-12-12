// 星火 Sim Core V3 · Era 0 史前演化（零剧透渐进细胞结构 × 9 项全物种统一演化科技 × 4 层硬科幻生命之树 × 星球地质词缀）
// 0 DOM / 0 WebGL / 0 外部依赖
// 铁律 1：前期细胞演化（前 6 项细胞科技与 6 座基础细胞结构）全物种 100% 一致，无任何早熟分叉；
// 铁律 2：Era 0 所有科技与演化节点仅作用于 Era 0 本身并导向物种分化，绝不向 Era 1–3 附加任何跨时代数值加成！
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
  // 1. 8 座渐进解锁细胞与器官基础设施（严格零剧透：随 RNA/DNA/结构/科技逐步浮现）
  // =========================================================================
  const EVO_STRUCTURES = [
    {
      id: 'membrane',
      name: '磷脂细胞膜',
      desc: '包裹原始反应腔室：每层扩展 RNA 上限 (+14，每座线粒体再额外 +8)',
      baseCost: { rna: 4 },
      scale: 1.28,
      unlockRule: { type: 'peak_rna', value: 8 }
    },
    {
      id: 'organelles',
      name: '核糖体与细胞器',
      desc: '自动催化合成 RNA 链（基础 +0.95/s，随催化核酶与有性繁殖阶梯跃升）',
      baseCost: { rna: 10, dna: 3 },
      scale: 1.32,
      unlockRule: { type: 'peak_dna', value: 4 }
    },
    {
      id: 'nucleus',
      name: '转录细胞核',
      desc: '将游离 RNA 自动转录固化为 DNA（-1.8 RNA/s → +0.85 DNA/s；多细胞化后大幅降蠕变，基因调控后产速 ×1.85）',
      baseCost: { rna: 22, dna: 10 },
      scale: 1.36,
      reducedScaleTech: 'multicellularity',
      reducedScale: 1.24,
      unlockRule: { type: 'struct', id: 'organelles', count: 2 }
    },
    {
      id: 'eukaryote',
      name: '真核双层核膜',
      desc: '稳定封装长链双螺旋遗传信息：每座扩展 DNA 上限 (+22，每座线粒体再额外 +14)',
      baseCost: { rna: 18, dna: 14 },
      scale: 1.30,
      unlockRule: { type: 'struct', id: 'nucleus', count: 1 }
    },
    {
      id: 'mitochondria',
      name: '线粒体供能体',
      desc: '内共生能量中枢：放大每座细胞膜(+8 RNA)与核膜(+14 DNA)容量，并全面提速合成与转录',
      baseCost: { rna: 48, dna: 32 },
      scale: 1.38,
      unlockRule: { type: 'tech', id: 'endosymbiosis' }
    },
    {
      id: 'golgi',
      name: '高尔基分泌囊泡',
      desc: '高效分拣折叠蛋白与核酸：每座 +24 RNA/+20 DNA 上限，并令核糖体与细胞核协同提速 +14%',
      baseCost: { rna: 65, dna: 46 },
      scale: 1.36,
      unlockRule: { type: 'tech', id: 'sexual_reproduction' }
    },
    {
      id: 'tissue',
      name: '多细胞分化组织',
      desc: '分工协作的原始组织层：每座 +36 RNA/+52 DNA 上限，并自主消耗 1.1 RNA/s 额外复制 +1.25 DNA/s',
      baseCost: { rna: 110, dna: 85 },
      scale: 1.34,
      unlockRule: { type: 'tech', id: 'multicellularity' }
    },
    {
      id: 'neural_ganglion',
      name: '原始神经节',
      desc: '跨组织电化学信号中枢：每座 +95 RNA/+95 DNA 上限、转录 +18%，并降低神经觉醒门槛 6%（最高 -24%）',
      baseCost: { rna: 185, dna: 155 },
      scale: 1.34,
      unlockRule: { type: 'tech', id: 'homeostasis' }
    }
  ];

  // =========================================================================
  // 2. 9 项全物种统一演化科技（0 分叉、0 跨时代加成，每项均实质改写 Era 0 机制）
  // =========================================================================
  const EVO_TECHS = [
    {
      id: 'ribozyme_catalysis',
      act: 1,
      name: '催化核酶',
      desc: 'RNA 分子获得自催化折叠能力：手点 RNA +45%，核糖体产 RNA +35%，并开启史前行星化学事件（彗星有机雨/热泉脉冲）',
      cost: { rna: 16, dna: 8 },
      reqStruct: { id: 'organelles', count: 1 }
    },
    {
      id: 'dna_proofreading',
      act: 1,
      name: '错配修复酶',
      desc: '大幅降低双螺旋复制错误损耗：细胞核转录耗 RNA -25%（1.8 → 1.35/s），DNA 转录速率 +25%',
      cost: { rna: 34, dna: 22 },
      reqTechs: ['ribozyme_catalysis'],
      reqStruct: { id: 'nucleus', count: 1 }
    },
    {
      id: 'endosymbiosis',
      act: 1,
      name: '内共生真核跃迁',
      desc: '吞噬好氧原核生物形成稳定共生：解锁「线粒体供能体」，磷脂细胞膜与真核核膜基础容量 +20%',
      cost: { rna: 52, dna: 42 },
      reqTechs: ['dna_proofreading'],
      reqStruct: { id: 'eukaryote', count: 1 }
    },
    {
      id: 'sexual_reproduction',
      act: 2,
      name: '有性繁殖与基因重组',
      desc: '减数分裂极大加快演化速率：解锁「高尔基分泌囊泡」与主动技能「⚡ 诱变脉冲」（耗 40% RNA 爆发固化 DNA），核糖体基础产 RNA +0.75/s',
      cost: { rna: 80, dna: 72 },
      reqTechs: ['endosymbiosis'],
      reqStruct: { id: 'mitochondria', count: 1 }
    },
    {
      id: 'multicellularity',
      act: 2,
      name: '多细胞集落化',
      desc: '单细胞聚合成协同有机体：解锁「多细胞分化组织」，并令「转录细胞核」建造成本蠕变骤降（1.36 → 1.24）',
      cost: { rna: 120, dna: 110 },
      reqTechs: ['sexual_reproduction']
    },
    {
      id: 'homeobox_reg',
      act: 2,
      name: '同源异形基因调控',
      desc: '体轴与发育蓝图成形：细胞核与分化组织 DNA 产速直接 ×1.85，并正式开启第三幕「生命之树 · 生物界大分化」！',
      cost: { rna: 160, dna: 145 },
      reqTechs: ['multicellularity']
    },
    {
      id: 'chemotaxis',
      act: 3,
      name: '化学趋性与原始感光',
      desc: '生物开始主动感知光线、温差与化学梯度：全体细胞/组织结构 RNA 与 DNA 产速 +28%，史前随机事件收益翻倍',
      cost: { rna: 205, dna: 185 },
      reqTechs: ['homeobox_reg'],
      reqTreeStage: 1
    },
    {
      id: 'homeostasis',
      act: 3,
      name: '循环系统与内环境稳态',
      desc: '体液循环与代谢稳态建立：解锁终阶器官「原始神经节」，线粒体综合容量与供能加成 +35%',
      cost: { rna: 255, dna: 225 },
      reqTechs: ['chemotaxis'],
      reqTreeStage: 2
    },
    {
      id: 'encephalization',
      act: 3,
      name: '中枢神经突触爆发',
      desc: '高级神经回路密集互联：全体合成与转录速率 +35%，RNA 与 DNA 总容量上限 +25%，冲刺最终神经觉醒！',
      cost: { rna: 315, dna: 280 },
      reqTechs: ['homeostasis'],
      reqTreeStage: 3
    }
  ];

  // =========================================================================
  // 3. 第三幕 · 4 层硬科幻生命之树（仅在研发「同源异形基因调控」后才出现分叉！）
  //    treeStage: 0(生物界) -> 1(体腔/栖息) -> 2(高等纲目) -> 3(终阶定型) -> 4(神经觉醒)
  // =========================================================================
  const EVO_BRANCHES = [
    // ---------- Layer 0 -> 1: 生物界 3 选 1 ----------
    {
      id: 'kingdom_animal',
      stage: 0,
      nextStage: 1,
      group: 'kingdom',
      name: '细胞吞噬 · 动物界',
      desc: '发展异养吞噬、主动运动与快速神经反射，通向陆栖脊椎、节肢、两栖或深海智慧族',
      cost: { dna: 165 },
      sets: { kingdom: 'animal' }
    },
    {
      id: 'kingdom_plant',
      stage: 0,
      nextStage: 1,
      group: 'kingdom',
      name: '叶绿体共生 · 植物界',
      desc: '捕获光合蓝藻并固化纤维素细胞壁，通向陆生维管巨木、荒漠肉质或深海巨藻族',
      cost: { dna: 165 },
      sets: { kingdom: 'plant' }
    },
    {
      id: 'kingdom_fungi',
      stage: 0,
      nextStage: 1,
      group: 'kingdom',
      name: '几丁质菌丝 · 真菌界',
      desc: '以胞外酶解与地下菌丝网形成分解者闭环，通向地衣、菌网或伞菌文明',
      cost: { dna: 165 },
      sets: { kingdom: 'fungi' }
    },

    // ---------- Layer 1 -> 2: 体腔与栖息介质分化 ----------
    {
      id: 'clade_bilateria',
      stage: 1,
      nextStage: 2,
      group: 'clade',
      name: '两侧对称与体腔演化 · 陆栖/两栖动物',
      desc: '形成头尾轴向与体腔循环，为登陆演化出节肢、两栖、羊膜卵生与胎生哺乳铺平道路',
      cost: { dna: 215 },
      req: { kingdom: 'animal' },
      sets: { medium: 'land', clade: 'bilateria' }
    },
    {
      id: 'clade_aquatic_animal',
      stage: 1,
      nextStage: 2,
      group: 'clade',
      name: '深海鳃裂与流体体构 · 水栖动物',
      desc: '全面适应高压海洋与热泉裂谷，通向头足多腕智慧体、甲壳螯肢与深海鲸豚',
      cost: { dna: 215 },
      req: { kingdom: 'animal' },
      sets: { medium: 'ocean', clade: 'aquatic_animal' }
    },
    {
      id: 'clade_vascular_plant',
      stage: 1,
      nextStage: 2,
      group: 'clade',
      name: '维管束与木质化 · 陆生维管植物',
      desc: '发展根茎叶导水维管与木质支撑组织，迈向陆地森林、荒漠与捕虫演化路线',
      cost: { dna: 215 },
      req: { kingdom: 'plant' },
      sets: { medium: 'land', clade: 'vascular_plant' }
    },
    {
      id: 'clade_marine_algae',
      stage: 1,
      nextStage: 2,
      group: 'clade',
      name: '固着器与气囊藻体 · 深海巨藻',
      desc: '以气囊浮力与巨型藻叶占据浅礁与涌升流海域，形成海底立体藻林谱系',
      cost: { dna: 215 },
      req: { kingdom: 'plant' },
      sets: { medium: 'ocean', clade: 'marine_algae' }
    },
    {
      id: 'clade_mycelium',
      stage: 1,
      nextStage: 2,
      group: 'clade',
      isLinear: true,
      name: '孢子囊与菌丝网 · 陆生高等真菌',
      desc: '发展跨岩层延伸的营养菌丝体与抗逆孢子扩散结构，奠定真菌谱系体构基础',
      cost: { dna: 215 },
      req: { kingdom: 'fungi' },
      sets: { medium: 'land', clade: 'mycelium' }
    },

    // ---------- Layer 2 -> 3: 高等纲目与繁殖策略分化 ----------
    {
      id: 'order_mammal',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '恒温胎生哺乳 · 哺乳纲',
      desc: '高代谢恒温、毛发隔热与漫长育幼期极大促进脑容扩张（下阶分化：直立类人 vs 掠食兽类）',
      cost: { dna: 265 },
      req: { clade: 'bilateria' },
      sets: { order: 'mammal' }
    },
    {
      id: 'order_amniote_egg',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '硬壳羊膜卵 · 蜥形纲',
      desc: '摆脱对水体产卵的依赖，占领广阔内陆高地与天空（下阶分化：恒温鸟翼 vs 变温爬行）',
      cost: { dna: 265 },
      req: { clade: 'bilateria' },
      sets: { order: 'amniote_egg' }
    },
    {
      id: 'order_insectoid',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '外骨骼与分节附肢 · 节肢纲',
      desc: '几丁质外骨骼与高繁衍集群架构（演化方向：蚁族 / 螳螂族 / 蛛族）',
      cost: { dna: 265 },
      req: { clade: 'bilateria' },
      sets: { order: 'insectoid' }
    },
    {
      id: 'order_amphibian',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '湿皮与两栖变态 · 两栖纲',
      desc: '保留水陆双栖皮肤呼吸与藻类共生潜能（演化方向：绿螈族）',
      cost: { dna: 265 },
      req: { clade: 'bilateria' },
      sets: { order: 'amphibian' }
    },
    {
      id: 'order_cephalopod',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '头足多腕与神经环 · 软体水栖',
      desc: '高度发达的色素伪装、喷射推进与多腕工具操控（演化方向：章鱼族 / 乌贼族）',
      cost: { dna: 265 },
      req: { clade: 'aquatic_animal' },
      sets: { order: 'cephalopod' }
    },
    {
      id: 'order_marine_fauna',
      stage: 2,
      nextStage: 3,
      group: 'order',
      name: '甲壳螯肢与深海声呐 · 硬壳/巨鲸水栖',
      desc: '极端深海压差耐受与长距离声波通讯（演化方向：蟹族 / 鲸豚族）',
      cost: { dna: 265 },
      req: { clade: 'aquatic_animal' },
      sets: { order: 'marine_fauna' }
    },
    {
      id: 'order_plant_land',
      stage: 2,
      nextStage: 3,
      group: 'order',
      isLinear: true,
      name: '光合根系分化 · 陆生高等植物',
      desc: '形成深层矿化根系与季节性光合调控，走向陆生智慧植物演化终阶',
      cost: { dna: 265 },
      req: { clade: 'vascular_plant' },
      sets: { order: 'plant_land' }
    },
    {
      id: 'order_plant_ocean',
      stage: 2,
      nextStage: 3,
      group: 'order',
      isLinear: true,
      name: '潮汐光感藻群 · 深海智藻',
      desc: '借洋流营养循环与生物荧光构建海底藻群传感网络',
      cost: { dna: 265 },
      req: { clade: 'marine_algae' },
      sets: { order: 'plant_ocean' }
    },
    {
      id: 'order_fungi',
      stage: 2,
      nextStage: 3,
      group: 'order',
      isLinear: true,
      name: '共感菌丝集群 · 高等智菌',
      desc: '通过地下化学信使网络整合整片流域的腐殖养分与感官信息',
      cost: { dna: 265 },
      req: { clade: 'mycelium' },
      sets: { order: 'fungi' }
    },

    // ---------- Layer 3 -> 4: 体温与终阶神经体构定型 ----------
    {
      id: 'final_humanoid',
      stage: 3,
      nextStage: 4,
      group: 'final',
      name: '直立灵巧肢 · 类人支系',
      desc: '解放上肢与精细对生拇指，通向：人类 / 冰原人',
      cost: { dna: 315 },
      req: { order: 'mammal' },
      sets: { genusId: 'humanoid', finalBranch: 'final_humanoid', speciesPool: ['homo_sapiens', 'homo_borealis'] }
    },
    {
      id: 'final_carnivora',
      stage: 3,
      nextStage: 4,
      group: 'final',
      name: '敏锐掠食爪 · 兽类支系',
      desc: '高效群体围猎与敏锐夜视感官，通向：狼族 / 猫族',
      cost: { dna: 315 },
      req: { order: 'mammal' },
      sets: { genusId: 'carnivora', finalBranch: 'final_carnivora', speciesPool: ['lupine', 'felid'] }
    },
    {
      id: 'final_avian',
      stage: 3,
      nextStage: 4,
      group: 'final',
      name: '恒温中空翼 · 鸟类支系',
      desc: '轻量化气囊骨骼与高空滑翔视野，通向：鸦族 / 翼龙族',
      cost: { dna: 315 },
      req: { order: 'amniote_egg' },
      sets: { genusId: 'avian', finalBranch: 'final_avian', speciesPool: ['corvid', 'pterosaur'] }
    },
    {
      id: 'final_reptilian',
      stage: 3,
      nextStage: 4,
      group: 'final',
      name: '变温厚鳞躯 · 爬行支系',
      desc: '低耗能变温生理与坚韧角质鳞甲，通向：壁虎族 / 陆龟族',
      cost: { dna: 315 },
      req: { order: 'amniote_egg' },
      sets: { genusId: 'reptilian', finalBranch: 'final_reptilian', speciesPool: ['gecko', 'tortoisan'] }
    },
    {
      id: 'final_insectoid',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '外骨骼集群神经网络',
      desc: '信息素协同与高密复眼感知定型，通向：蚁族 / 螳螂族 / 蛛族',
      cost: { dna: 315 },
      req: { order: 'insectoid' },
      sets: { genusId: 'insectoid', finalBranch: 'final_insectoid', speciesPool: ['antid', 'mantis', 'arachnid'] }
    },
    {
      id: 'final_amphibian',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '水陆共栖感官系统',
      desc: '体表共生叶绿细胞与水陆双栖神经协调定型，通向：绿螈族',
      cost: { dna: 315 },
      req: { order: 'amphibian' },
      sets: { genusId: 'amphibian', finalBranch: 'final_amphibian', speciesPool: ['chlorosalamander'] }
    },
    {
      id: 'final_cephalopod',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '分布式腕足大脑',
      desc: '八腕独立神经节与主脑高速协同定型，通向：章鱼族 / 乌贼族',
      cost: { dna: 315 },
      req: { order: 'cephalopod' },
      sets: { genusId: 'aquatic_symbiotic', finalBranch: 'final_cephalopod', speciesPool: ['octigoran', 'teuthid'] }
    },
    {
      id: 'final_marine_fauna',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '高压甲壳与回声定位',
      desc: '抗压深海躯体与声呐脑回定型，通向：蟹族 / 鲸豚族',
      cost: { dna: 315 },
      req: { order: 'marine_fauna' },
      sets: { genusId: 'aquatic_symbiotic', finalBranch: 'final_marine_fauna', speciesPool: ['carcinid', 'cetacean'] }
    },
    {
      id: 'final_plant_land',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '维管电信号网络',
      desc: '木质维管脉冲传导与根际共生定型，通向：巨木族 / 仙人掌族 / 捕蝇草族',
      cost: { dna: 315 },
      req: { order: 'plant_land' },
      sets: { genusId: 'plant', finalBranch: 'final_plant_land', speciesPool: ['arborean', 'cactoid', 'dionaean'] }
    },
    {
      id: 'final_plant_ocean',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '洋流共振藻群意识',
      desc: '整片巨藻森林形成统一生物电共振中枢，通向：巨藻族',
      cost: { dna: 315 },
      req: { order: 'plant_ocean' },
      sets: { genusId: 'plant', finalBranch: 'final_plant_ocean', speciesPool: ['laminarian'] }
    },
    {
      id: 'final_fungi',
      stage: 3,
      nextStage: 4,
      group: 'final',
      isLinear: true,
      name: '地下菌丝信息矩阵',
      desc: '跨地域菌丝突触矩阵觉醒自我意识，通向：地衣族 / 菌网族 / 伞菌族',
      cost: { dna: 315 },
      req: { order: 'fungi' },
      sets: { genusId: 'fungi', finalBranch: 'final_fungi', speciesPool: ['lichenoid', 'mycelial', 'agaric'] }
    }
  ];

  // 终阶神经觉醒（进入 Era 1）基础消耗（受原始神经节减免最高 -24%）
  const AWAKEN_COST = { rna: 400, dna: 380 };

  // Era 0 史前行星随机化学事件（研发「催化核酶」后周期触发）
  const EVO_EVENTS = [
    {
      id: 'rna_comet',
      name: '富碳彗星有机雨',
      target: 'rna',
      pctCap: 0.14,
      minGain: 8,
      log: '一颗含氮碳质陨石掠过大气，原始海洋中游离核酸浓度激增'
    },
    {
      id: 'vent_pulse',
      name: '海底黑烟囱热泉脉动',
      target: 'dna',
      pctCap: 0.12,
      minGain: 6,
      log: '矿物质热泉释放高能催化脉冲，双链 DNA 复制效率瞬时暴涨'
    },
    {
      id: 'uv_burst',
      name: '恒星紫外碱基聚合潮',
      target: 'both',
      pctCap: 0.09,
      minGain: 5,
      log: '浅水滩涂受强紫外辐照引发碱基链爆发式重组'
    }
  ];

  // =========================================================================
  // 4. 星球地质矿脉词缀（8 种硬科幻行星地质特征，影响 Era 1–3 地貌节点与副产）
  // =========================================================================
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
  const EVO_TECH_BY_ID = Object.fromEntries(EVO_TECHS.map(t => [t.id, t]));
  const EVO_BRANCH_BY_ID = Object.fromEntries(EVO_BRANCHES.map(b => [b.id, b]));
  const AFFIX_BY_ID = Object.fromEntries(PLANET_AFFIXES.map(a => [a.id, a]));

  // 根据最终物种反查其完整的 4 层生命之树路径（供自动压测机器人与文档校验复用）
  function getEvolutionTreePathForSpecies(speciesId) {
    const finalBr = EVO_BRANCHES.find(b => b.stage === 3 && b.sets && Array.isArray(b.sets.speciesPool) && b.sets.speciesPool.includes(speciesId));
    if (!finalBr) return [];
    const orderBr = EVO_BRANCHES.find(b => b.stage === 2 && b.sets && b.sets.order === finalBr.req.order);
    const cladeBr = orderBr && EVO_BRANCHES.find(b => b.stage === 1 && b.sets && b.sets.clade === orderBr.req.clade);
    const kingBr = cladeBr && EVO_BRANCHES.find(b => b.stage === 0 && b.sets && b.sets.kingdom === cladeBr.req.kingdom);
    return [kingBr && kingBr.id, cladeBr && cladeBr.id, orderBr && orderBr.id, finalBr.id].filter(Boolean);
  }

  function seededPick(seed, list) {
    const s = Math.abs(Math.floor(Number(seed) || 104729));
    return list[s % list.length];
  }

  return {
    EVO_STRUCTURES,
    EVO_TECHS,
    EVO_BRANCHES,
    EVO_EVENTS,
    AWAKEN_COST,
    PLANET_AFFIXES,
    EVO_STRUCT_BY_ID,
    EVO_TECH_BY_ID,
    EVO_BRANCH_BY_ID,
    AFFIX_BY_ID,
    getEvolutionTreePathForSpecies,
    seededPick
  };
});
