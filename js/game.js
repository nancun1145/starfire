(function () {
      'use strict';

      /* =====================================================================
       * 1. GAME DATA TABLES (8–15 Min Evolve Pacing + Bug-Free Formulas)
       * ===================================================================== */
      const SAVE_KEY = 'epoch_genesis_era0_v4';
      const LEGACY_KEYS = ['epoch_genesis_era0_v3', 'epoch_genesis_era0_v2'];

      const RESOURCES = {
        rna:     { id: 'rna',     name: 'RNA',    sub: '基础遗传', color: '#0f766e', stroke: '#0d9488', bar: 'bg-teal-600',   baseCap: 120 },
        dna:     { id: 'dna',     name: 'DNA',    sub: '稳定基因', color: '#b45309', stroke: '#d97706', bar: 'bg-amber-600',  baseCap: 75 },
        protein: { id: 'protein', name: '蛋白质', sub: '身体材料', color: '#c2410c', stroke: '#ea580c', bar: 'bg-orange-600', baseCap: 100 },
        atp:     { id: 'atp',     name: 'ATP',    sub: '细胞能量', color: '#a16207', stroke: '#ca8a04', bar: 'bg-yellow-600', baseCap: 150 },
        biomass: { id: 'biomass', name: '生物质', sub: '血肉组织', color: '#3f6212', stroke: '#65a30d', bar: 'bg-lime-700',   baseCap: 180 }
      };

      const STRUCTURES = [
        {
          id: 'membrane',
          name: '细胞膜',
          tag: '上限',
          unlockHint: '初始可用',
          desc: '把细胞包起来，能装更多遗传物质。',
          baseCost: { rna: 14 },
          scale: 1.24,
          effectDesc: 'RNA 上限 +75 · DNA 上限 +40',
          unlocked: () => true
        },
        {
          id: 'organelle',
          name: '细胞器',
          tag: '产出',
          unlockHint: '需：细胞膜 1 级 或 研究「形成细胞」',
          desc: '在海水里自动吸收养分，持续产出 RNA。',
          baseCost: { rna: 24, dna: 5 },
          scale: 1.25,
          effectDesc: 'RNA +0.95 / 秒',
          unlocked: (s) => s.structures.membrane >= 1 || !!s.techs.lipid_vesicle
        },
        {
          id: 'ribosome',
          name: '核糖体',
          tag: '蛋白',
          unlockHint: '需研究：「合成蛋白质」',
          desc: '组装蛋白质的小车间，每个还给 1 个基因点。',
          baseCost: { rna: 60, dna: 18 },
          scale: 1.26,
          effectDesc: '蛋白质 +0.60 / 秒 · 基因点 +1',
          unlocked: (s) => !!s.techs.rna_translation
        },
        {
          id: 'nucleus',
          name: '细胞核',
          tag: '基因',
          unlockHint: '需研究：「DNA 复制」与「合成蛋白质」',
          desc: '专门保存并复制 DNA，每个也给 1 个基因点。',
          baseCost: { rna: 95, dna: 32, protein: 24 },
          scale: 1.27,
          effectDesc: 'DNA +0.68 / 秒 · 上限 +65 · 基因点 +1',
          unlocked: (s) => !!s.techs.nucleic_replication && !!s.techs.rna_translation
        },
        {
          id: 'lysosome',
          name: '溶酶体',
          tag: '杀毒',
          unlockHint: '需研究：「免疫防御」',
          desc: '自动消灭来偷资源的病毒，拆解成额外 RNA 和 DNA。',
          baseCost: { dna: 48, protein: 38 },
          scale: 1.30,
          effectDesc: '自动杀病毒 · 掉落奖励 +25%/级',
          unlocked: (s) => !!s.techs.innate_immunity
        },
        {
          id: 'flagellum',
          name: '鞭毛',
          tag: '游动',
          unlockHint: '需研究：「摆尾游动」',
          desc: '长出尾巴主动找吃的，加快所有产出与点击采集。',
          baseCost: { dna: 58, protein: 46 },
          scale: 1.29,
          effectDesc: '总产出 +8% · 点击采集 +20%',
          unlocked: (s) => !!s.techs.motility
        },
        {
          id: 'mitochondria',
          name: '线粒体',
          tag: '供能',
          unlockHint: '需研究：「有氧呼吸」',
          desc: '细胞的发电厂，用氧气高效生产 ATP 能量。',
          baseCost: { dna: 95, protein: 78 },
          scale: 1.28,
          effectDesc: 'ATP +1.15 / 秒 · ATP 上限 +85',
          unlocked: (s) => !!s.techs.aerobic_respiration
        },
        {
          id: 'colony',
          name: '多细胞群',
          tag: '体型',
          unlockHint: '需研究：「多细胞生物」',
          desc: '很多细胞连成一体，开始长出生物质。',
          baseCost: { dna: 145, protein: 115, atp: 90 },
          scale: 1.30,
          effectDesc: '生物质 +0.95 / 秒 · 蛋白上限 +60',
          unlocked: (s) => !!s.techs.multicellular
        },
        {
          id: 'neural',
          name: '神经节',
          tag: '脑力',
          unlockHint: '需研究：「中枢神经」',
          desc: '长出早期脑子和眼睛，大幅加快整体发育。',
          baseCost: { dna: 220, atp: 175, biomass: 115 },
          scale: 1.32,
          effectDesc: '总产出 +14% · 生物质上限 +90',
          unlocked: (s) => !!s.techs.nervous_system
        }
      ];

      const TECHS = [
        {
          id: 'lipid_vesicle',
          name: '形成细胞',
          x: 58, y: 102,
          prereqs: [],
          cost: { rna: 22 },
          desc: '形成完整的细胞外壳。解锁「细胞器」和第 1 次突变，手动点 RNA +1。',
          stageLabel: '原初细胞'
        },
        {
          id: 'rna_translation',
          name: '合成蛋白质',
          x: 172, y: 52,
          prereqs: ['lipid_vesicle'],
          cost: { rna: 70, dna: 18 },
          desc: '学会制造蛋白质。解锁「核糖体」、海底「晶洞」与基因加点。',
          stageLabel: '原核细胞'
        },
        {
          id: 'nucleic_replication',
          name: 'DNA 复制',
          x: 172, y: 152,
          prereqs: ['lipid_vesicle'],
          cost: { rna: 88, dna: 26 },
          desc: '基因更稳定。手动合成 DNA 消耗减半、产出 +50%，可造「细胞核」。',
          stageLabel: '稳定基因'
        },
        {
          id: 'innate_immunity',
          name: '免疫防御',
          x: 295, y: 52,
          prereqs: ['rna_translation'],
          cost: { rna: 135, dna: 45, protein: 32 },
          desc: '能认出入侵的病毒。解锁「溶酶体」自动杀毒。'
        },
        {
          id: 'motility',
          name: '摆尾游动',
          x: 295, y: 152,
          prereqs: ['rna_translation', 'nucleic_replication'],
          cost: { rna: 145, dna: 52, protein: 30 },
          desc: '长出鞭毛在海里游动觅食。解锁「鞭毛」。'
        },
        {
          id: 'eukaryote',
          name: '真核细胞',
          x: 418, y: 102,
          prereqs: ['innate_immunity', 'motility'],
          cost: { rna: 230, dna: 95, protein: 68 },
          desc: '内部结构升级，所有资源上限 +80%，开启第 2 次突变（会引来氧气危机）。',
          stageLabel: '真核细胞'
        },
        {
          id: 'aerobic_respiration',
          name: '有氧呼吸',
          x: 535, y: 54,
          prereqs: ['eukaryote'],
          cost: { dna: 145, protein: 105 },
          desc: '把有毒氧气变成动力。解锁「ATP」和「线粒体」，可解决氧气危机。',
          stageLabel: '有氧呼吸'
        },
        {
          id: 'multicellular',
          name: '多细胞生物',
          x: 535, y: 150,
          prereqs: ['eukaryote', 'aerobic_respiration'],
          cost: { dna: 185, protein: 135, atp: 85 },
          desc: '告别单细胞！解锁「生物质」、海边「浅滩」和第 3 次突变。',
          stageLabel: '多细胞生物'
        },
        {
          id: 'nervous_system',
          name: '中枢神经',
          x: 640, y: 102,
          prereqs: ['aerobic_respiration', 'multicellular'],
          cost: { dna: 270, atp: 195, biomass: 130 },
          desc: '长出脊椎、鱼鳍和眼睛。解锁「神经节」，基础产出 +25%。',
          stageLabel: '早期鱼类'
        },
        {
          id: 'sentience',
          name: '诞生智慧',
          x: 718, y: 102,
          prereqs: ['nervous_system'],
          cost: { dna: 390, protein: 280, atp: 310, biomass: 240 },
          desc: '长出四肢，具备初步思考能力！可在「种族」页正式选定种族进入石器时代。',
          stageLabel: '准备上岸'
        }
      ];

      const MUTATION_TIERS = [
        {
          id: 'tier1',
          title: '第 1 次分岔：外膜软硬',
          unlockReq: (s) => !!s.techs.lipid_vesicle,
          unlockHint: '研究「形成细胞」后开启',
          cost: { dna: 15 },
          options: [
            { id: 'fluid_membrane', name: '柔软薄皮', effect: 'RNA 与蛋白质自动产出 +22%', desc: '表皮薄，吸收海水养分更快。' },
            { id: 'silicate_wall',  name: '坚硬外壳', effect: '全资源上限 +30%，病毒偷取减半', desc: '体表长出硬壳骨刺，耐撞防毒。' }
          ]
        },
        {
          id: 'tier2',
          title: '第 2 次分岔：怎么找吃的',
          unlockReq: (s) => !!s.techs.eukaryote,
          unlockHint: '研究「真核细胞」后开启',
          cost: { dna: 95, protein: 65 },
          options: [
            { id: 'chemosynthesis', name: '吸收热泉矿物', effect: '不怕冰封减产，ATP 与 RNA +25%', desc: '靠海底火山口过活，没阳光也不受影响。' },
            { id: 'phagocytosis',   name: '大口吞食猎物', effect: '抓营养泡和杀病毒奖励翻倍，点击 +45%', desc: '主动出击捕食，抢资源发育极快。' }
          ]
        },
        {
          id: 'tier3',
          title: '第 3 次分岔：身体长相',
          unlockReq: (s) => !!s.techs.multicellular,
          unlockHint: '研究「多细胞生物」后开启',
          cost: { dna: 190, atp: 140, biomass: 90 },
          options: [
            { id: 'bilateral', name: '流线鱼形', effect: '生物质与神经效率 +30%，队列变 7 格', desc: '有头有尾，游得快、反应灵敏。' },
            { id: 'colonial',  name: '抱团群居', effect: '升级涨价慢 10%，总产出 +20%，上限 +25%', desc: '个体连成一片共享养分，更好养活。' }
          ]
        }
      ];

      const CRISES = {
        oxidation: {
          id: 'oxidation',
          title: '氧气危机',
          penaltyDesc: '氧气中毒：RNA 与蛋白 -30%',
          desc: '海里蓝藻放出大量氧气！先研究「有氧呼吸」，再花 45 蛋白质、30 ATP 适应氧气。',
          resolveCost: { protein: 45, atp: 30 },
          canResolve: (s) => !!s.techs.aerobic_respiration,
          rewardLog: '成功适应氧气！氧气不再有毒，总产出永久 +15%。'
        },
        snowball: {
          id: 'snowball',
          title: '全球冰封',
          penaltyDesc: '海水结冰：产出 -35%（热泉流不怕）',
          desc: '地球冻成雪球！花 110 ATP、65 生物质合成抗冻蛋白扛过去。',
          resolveCost: { atp: 110, biomass: 65 },
          canResolve: () => true,
          rewardLog: '成功熬过冰河期！冰雪融化带来大量养分，总产出永久 +20%。'
        }
      };

      const GENE_CHANNELS = [
        { id: 'replication', name: '加速复制', desc: '每点：RNA、DNA 自动产出 +18%', color: 'text-teal-800', badgeBg: 'bg-teal-50 border-teal-200' },
        { id: 'synthesis',   name: '加速长身体', desc: '每点：蛋白质、生物质自动产出 +20%', color: 'text-orange-800', badgeBg: 'bg-orange-50 border-orange-200' },
        { id: 'bioenergy',   name: '强化供能', desc: '每点：ATP +22%，所有上限 +8%', color: 'text-amber-800', badgeBg: 'bg-amber-50 border-amber-200' }
      ];

      /* =====================================================================
       * EVOLVE-INSPIRED HARD-SCI-FI TAXONOMY: 6 BIOLOGICAL GENERA × 12 SPECIES
       * Zero fantasy/magic tropes — strictly evolutionary paleobiology & zoology!
       * ===================================================================== */
      const GENERA = [
        {
          id: 'humanoid',
          name: '类人',
          shortName: '类人',
          latin: '灵长支系',
          badgeCls: 'bg-amber-100 text-amber-900 border-amber-300',
          sharedTrait: { name: '双手灵巧', desc: '做工具和盖房快 12%，什么地形都能住。' },
          era0Desc: 'DNA 与神经产出 +12%',
          affinityMuts: ['fluid_membrane', 'phagocytosis', 'bilateral']
        },
        {
          id: 'carnivora',
          name: '兽类',
          shortName: '兽类',
          latin: '食肉哺乳系',
          badgeCls: 'bg-orange-100 text-orange-900 border-orange-300',
          sharedTrait: { name: '嗅觉灵敏', desc: '打猎与探路收益 +18%，风雪天不受影响。' },
          era0Desc: '手动采集与杀病毒奖励 +22%',
          affinityMuts: ['silicate_wall', 'phagocytosis', 'bilateral']
        },
        {
          id: 'reptilian',
          name: '爬行类',
          shortName: '爬行',
          latin: '鳞甲变温系',
          badgeCls: 'bg-emerald-100 text-emerald-900 border-emerald-300',
          sharedTrait: { name: '厚鳞耐旱', desc: '口粮和饮水省 18%，天生鳞片减伤 15%。' },
          era0Desc: '资源上限 +12% · 病毒偷取少 30%',
          affinityMuts: ['silicate_wall', 'chemosynthesis', 'bilateral']
        },
        {
          id: 'avian',
          name: '鸟类',
          shortName: '鸟类',
          latin: '中空羽翼系',
          badgeCls: 'bg-sky-100 text-sky-900 border-sky-300',
          sharedTrait: { name: '轻骨远视', desc: '盖房省石料 20%，视野和预警范围翻倍。' },
          era0Desc: 'ATP +15% · 鞭毛加速 +15%',
          affinityMuts: ['fluid_membrane', 'chemosynthesis', 'bilateral']
        },
        {
          id: 'insectoid',
          name: '昆虫',
          shortName: '昆虫',
          latin: '外骨骼群居系',
          badgeCls: 'bg-lime-100 text-lime-900 border-lime-300',
          sharedTrait: { name: '甲壳分工', desc: '建筑涨价更慢，人再多也不容易乱。' },
          era0Desc: '蛋白质 +12% · 器官涨价慢 4%',
          affinityMuts: ['silicate_wall', 'phagocytosis', 'colonial']
        },
        {
          id: 'aquatic_symbiotic',
          name: '水栖',
          shortName: '水栖',
          latin: '浅海两栖系',
          badgeCls: 'bg-teal-100 text-teal-900 border-teal-300',
          sharedTrait: { name: '亲水体质', desc: '海边捕捞 +25%，生物合成快 15%。' },
          era0Desc: 'RNA 与生物质 +12%',
          affinityMuts: ['fluid_membrane', 'chemosynthesis', 'colonial']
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
          id: 'corvid', genusId: 'avian', name: '鸦族', clade: '巧嘴智禽',
          tagline: '聪明爱攒东西、会编复杂工具，但骨头脆',
          lore: '鸟类里最聪明的族群，嘴爪配合能编绳结做机关，平时还喜欢到处藏余粮。',
          posTraits: [
            { name: '爱攒余粮', desc: '知识上限 +22%，粮仓损耗减半。' },
            { name: '巧嘴造物', desc: '工匠制作效率 +14%。' }
          ],
          negTrait: { name: '骨头较脆', desc: '穿不了重甲，近战受伤 +18%。' }
        },
        {
          id: 'pterosaur', genusId: 'avian', name: '翼龙族', clade: '跨海滑翔',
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
          id: 'octigoran', genusId: 'aquatic_symbiotic', name: '章鱼族', clade: '八腕多开',
          tagline: '八条触手同时干活，建造队列直接多 2 格',
          lore: '每条腕足都能独立干精细活，皮肤变色就能聊天，只是上岸去干热地区得多备水。',
          posTraits: [
            { name: '八腕多开', desc: '建造队列 +2，手工效率 +22%。' },
            { name: '变色交流', desc: '沟通极快，科研产出 +12%。' }
          ],
          negTrait: { name: '离不开水', desc: '干旱内陆与生火冶炼多花 15%。' }
        },
        {
          id: 'chlorosalamander', genusId: 'aquatic_symbiotic', name: '绿螈族', clade: '晒太阳回血',
          tagline: '皮肤带叶绿体，晴天晒太阳就能省三成口粮',
          lore: '半透明皮肤里住着共生绿藻，有太阳就不容易饿，断了尾巴也能自己长出来。',
          posTraits: [
            { name: '晒太阳顶饿', desc: '晴天与暖水期口粮消耗 -30%。' },
            { name: '断肢再生', desc: '恢复力惊人，伤病减员 -40%。' }
          ],
          negTrait: { name: '怕阴雨天', desc: '没太阳的阴天或冰期产出 -15%。' }
        }
      ];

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
        { name: '☀ 暖水', envLabel: '温暖浅海', rnaMult: 1.15, atpMult: 1.0,  desc: '阳光充足，RNA +15%' },
        { name: '🌊 暗流', envLabel: '养分上涌', rnaMult: 1.05, atpMult: 1.2,  desc: '海底养分翻涌，ATP 与蛋白 +20%' },
        { name: '🌙 平潮', envLabel: '平静海湾', rnaMult: 1.0,  atpMult: 1.08, desc: '海面平稳，ATP +8%' }
      ];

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
      function createDefaultState() {
        return {
          version: 4,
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
          structures: {
            membrane: 0,
            organelle: 0,
            ribosome: 0,
            nucleus: 0,
            lysosome: 0,
            flagellum: 0,
            mitochondria: 0,
            colony: 0,
            neural: 0
          },
          techs: {},
          mutations: { tier1: null, tier2: null, tier3: null },
          activeCrisis: null,
          resolvedCrises: {},
          selectedTechId: 'lipid_vesicle',
          geneAlloc: { replication: 0, synthesis: 0, bioenergy: 0 },
          queue: [],
          selectedGenusFilter: 'all',
          selectedSpeciesId: 'homo_sapiens',
          selectedHabitatId: 'valley',
          traits: { metabolism: 'omnivore', habitat: 'valley', social: 'curious' },
          speciesFinalized: null,
          activeBuff: null,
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

      // Interactive 2.5D Pixel Diorama Entities (Coordinates in 1120 x 625 world pixel space)
      let predator = { active: false, x: 690, y: 285, hp: 2, maxHp: 2, cooldown: 24, autoTimer: 0, hitFlash: 0 };
      let vesicle = { active: false, x: 355, y: 398, vx: 42, vy: 0, cooldown: 10 };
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

      function getActiveSpeciesDef() {
        const sid = (state.speciesFinalized && state.speciesFinalized.speciesId)
          ? state.speciesFinalized.speciesId
          : (state.selectedSpeciesId || 'homo_sapiens');
        return SPECIES_CATALOG.find(s => s.id === sid) || SPECIES_CATALOG[0];
      }

      function getActiveGenusDef() {
        const sp = getActiveSpeciesDef();
        return GENERA.find(g => g.id === sp.genusId) || GENERA[0];
      }

      function computeSpeciesAffinity(spec) {
        const g = GENERA.find(x => x.id === spec.genusId) || GENERA[0];
        let matches = 0;
        for (const m of g.affinityMuts) {
          if (hasMut(m)) matches++;
        }
        return {
          matches,
          bonusPct: matches * 5,
          stars: '★'.repeat(matches) + '☆'.repeat(3 - matches)
        };
      }

      function getMaxQueue() {
        const base = state.mutations.tier3 === 'bilateral' ? 7 : 5;
        const sp = getActiveSpeciesDef();
        return base + (sp && sp.id === 'octigoran' ? 2 : 0);
      }

      function getEffectiveMult() {
        return heldModifierMult || state.buyMult;
      }

      function getTotalGenePoints() {
        return (state.structures.ribosome || 0) + (state.structures.nucleus || 0);
      }

      function getUsedGenePoints() {
        const g = state.geneAlloc;
        return (g.replication || 0) + (g.synthesis || 0) + (g.bioenergy || 0);
      }

      function hasMut(id) {
        return Object.values(state.mutations).includes(id);
      }

      function getParasiteDrainFactor() {
        if (!predator.active) return 1;
        const basePenalty = hasMut('silicate_wall') ? 0.09 : 0.18;
        const repShield = getActiveGenusDef().id === 'reptilian' ? 0.70 : 1.0;
        return 1 - basePenalty * repShield;
      }

      function getGlobalMultiplier() {
        let m = 1;
        const gId = getActiveGenusDef().id;
        const flagRate = gId === 'avian' ? 0.092 : 0.08;
        const neurRate = gId === 'humanoid' ? 0.157 : 0.14;
        m *= (1 + (state.structures.flagellum || 0) * flagRate);
        m *= (1 + (state.structures.neural || 0) * neurRate);
        if (hasMut('colonial')) m *= 1.20;
        if (state.resolvedCrises.oxidation) m *= 1.15;
        if (state.resolvedCrises.snowball) m *= 1.20;
        if (state.activeBuff && state.activeBuff.remainingSec > 0) m *= state.activeBuff.mult;
        m *= getParasiteDrainFactor();
        return m;
      }

      function getCaps() {
        const eukMult = state.techs.eukaryote ? 1.8 : 1;
        const bioCapMult = 1 + (state.geneAlloc.bioenergy || 0) * 0.08;
        const wallMult = hasMut('silicate_wall') ? 1.30 : 1;
        const colMult = hasMut('colonial') ? 1.25 : 1;
        const genusCapMult = getActiveGenusDef().id === 'reptilian' ? 1.12 : 1;
        const mult = eukMult * bioCapMult * wallMult * colMult * genusCapMult;

        return {
          rna:     Math.round((RESOURCES.rna.baseCap + state.structures.membrane * 75) * mult),
          dna:     Math.round((RESOURCES.dna.baseCap + state.structures.membrane * 40 + state.structures.nucleus * 65) * mult),
          protein: Math.round((RESOURCES.protein.baseCap + state.structures.ribosome * 48 + state.structures.colony * 60) * mult),
          atp:     Math.round((RESOURCES.atp.baseCap + state.structures.mitochondria * 85) * mult),
          biomass: Math.round((RESOURCES.biomass.baseCap + state.structures.colony * 75 + state.structures.neural * 90) * mult)
        };
      }

      function getRates() {
        const gMult = getGlobalMultiplier();
        const season = SEASONS[state.seasonIdx] || SEASONS[0];
        const neuroBonus = state.techs.nervous_system ? 1.25 : 1;
        const repBoost = 1 + (state.geneAlloc.replication || 0) * 0.18;
        const synBoost = 1 + (state.geneAlloc.synthesis || 0) * 0.20;
        const nrgBoost = 1 + (state.geneAlloc.bioenergy || 0) * 0.22;

        const fluidMult = hasMut('fluid_membrane') ? 1.22 : 1;
        const chemoMult = hasMut('chemosynthesis') ? 1.25 : 1;
        const bilatMult = hasMut('bilateral') ? 1.30 : 1;

        const oxPenalty = (state.activeCrisis === 'oxidation') ? 0.70 : 1;
        const snowPenalty = (state.activeCrisis === 'snowball' && !hasMut('chemosynthesis')) ? 0.65 : 1;

        const gId = getActiveGenusDef().id;
        const rnaGenus = gId === 'aquatic_symbiotic' ? 1.12 : 1;
        const dnaGenus = gId === 'humanoid' ? 1.12 : 1;
        const proGenus = gId === 'insectoid' ? 1.12 : 1;
        const atpGenus = gId === 'avian' ? 1.15 : 1;
        const bioGenus = gId === 'aquatic_symbiotic' ? 1.12 : 1;

        return {
          rna:     state.structures.organelle * 0.95 * repBoost * fluidMult * chemoMult * season.rnaMult * neuroBonus * oxPenalty * snowPenalty * rnaGenus * gMult,
          dna:     state.structures.nucleus * 0.68 * repBoost * neuroBonus * snowPenalty * dnaGenus * gMult,
          protein: state.structures.ribosome * 0.60 * synBoost * fluidMult * season.atpMult * neuroBonus * oxPenalty * snowPenalty * proGenus * gMult,
          atp:     state.structures.mitochondria * 1.15 * nrgBoost * chemoMult * season.atpMult * atpGenus * gMult,
          biomass: state.structures.colony * 0.95 * synBoost * bilatMult * snowPenalty * bioGenus * gMult
        };
      }

      function getEffectiveScale(def) {
        let delta = def.scale - 1;
        if (hasMut('colonial')) delta *= 0.90;
        if (getActiveGenusDef().id === 'insectoid') delta *= 0.96;
        return Number((1 + delta).toFixed(3));
      }

      function getStructureSingleCost(def, offset = 0) {
        const owned = (state.structures[def.id] || 0) + offset;
        const factor = Math.pow(getEffectiveScale(def), owned);
        const c = {};
        for (const [k, base] of Object.entries(def.baseCost)) {
          c[k] = Math.ceil(base * factor);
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

      function addLog(text, type = 'info') {
        state.logs.unshift({
          time: (state.ageMa / 100).toFixed(1) + '亿年前',
          type,
          text
        });
        if (state.logs.length > 80) state.logs.pop();
        renderLogs();
      }

      function isTechAvailable(t) {
        if (state.techs[t.id]) return false;
        return t.prereqs.every(p => !!state.techs[p]);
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

      // 416 x 234 Native Pixel-Art Framebuffer (~2x-3x crisp integer-feel pixel blocks!)
      const WORLD_W = 416;
      const WORLD_H = 234;
      const worldCanvas = document.createElement('canvas');
      worldCanvas.width = WORLD_W;
      worldCanvas.height = WORLD_H;
      const wCtx = worldCanvas.getContext('2d', { alpha: false });
      wCtx.imageSmoothingEnabled = false;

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
          im.src = uri;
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
      let lastLiveEpochNum = 1;
      let epochTransitionFlash = 0;

      const ventBubbles = [];
      const reefBubbles = [];
      const waterfallDrops = [];
      const envMotes = [];
      const bgFishSchool = [];
      const trilobiteWalkers = [];
      const burstParticles = [];
      const kelpClusters = [
        { x: 134, y: 124, h: 34, ph: 0.0 },
        { x: 146, y: 112, h: 42, ph: 1.1 },
        { x: 234, y: 106, h: 36, ph: 2.3 },
        { x: 248, y: 115, h: 44, ph: 0.7 },
        { x: 261, y: 104, h: 32, ph: 1.9 }
      ];

      function initVoxelScene3D() {
        preloadPixelAssets();
        ventBubbles.length = 0;
        const ventOrigins = [[50, 84], [103, 68], [121, 169]];
        for (let i = 0; i < 28; i++) {
          const o = ventOrigins[i % 3];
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
        for (let i = 0; i < 18; i++) {
          const rx = i % 2 === 0 ? 283 : 301;
          const ry = i % 2 === 0 ? 158 : 89;
          reefBubbles.push({
            ox: rx, oy: ry,
            x: rx + (Math.random() - 0.5) * 22,
            y: ry - Math.random() * 28,
            vy: 6.5 + Math.random() * 7,
            phase: Math.random() * 6.28
          });
        }
        waterfallDrops.length = 0;
        for (let i = 0; i < 22; i++) {
          waterfallDrops.push({
            prog: Math.random(),
            spd: 0.65 + Math.random() * 0.45,
            lane: (Math.random() - 0.5) * 7
          });
        }
        envMotes.length = 0;
        for (let i = 0; i < 34; i++) {
          envMotes.push({
            x: Math.random() * WORLD_W,
            y: Math.random() * WORLD_H,
            vx: 9 + Math.random() * 14,
            vy: 6 + Math.random() * 10,
            ph: Math.random() * 6.28
          });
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
        trilobiteWalkers.length = 0;
        const trSpots = [[156, 175, 17, 6, 0.45], [214, 178, 20, 6, 0.38], [244, 150, 13, 5, 0.52]];
        trSpots.forEach((p, idx) => {
          trilobiteWalkers.push({ cx: p[0], cy: p[1], rx: p[2], ry: p[3], spd: p[4], phase: idx * 2.1 });
        });
        resizeScene3D();
      }

      function getLiveEpochNumber() {
        const showSp = previewSpecies3D || !!state.speciesFinalized;
        const hasLand = !!state.unlockedRes.biomass && (!!state.techs.nervous_system || !!state.techs.sentience || showSp);
        if (hasLand || showSp) return 5;
        if (!!state.techs.multicellular || (state.structures.colony || 0) > 0 || !!state.techs.nervous_system) return 4;
        if (!!state.techs.eukaryote || !!state.techs.aerobic_respiration || (state.structures.nucleus || 0) > 0 || (state.structures.mitochondria || 0) > 0) return 3;
        if (!!state.techs.rna_translation || !!state.techs.nucleic_replication || !!state.unlockedRes.protein || (state.structures.ribosome || 0) > 0) return 2;
        return 1;
      }

      function getSceneEpochInfo() {
        const liveNum = getLiveEpochNumber();
        if (liveNum > lastLiveEpochNum) {
          const msgs = {
            2: '浅海岩石长出蓝藻叠层石，开始释放氧气泡，海水逐渐清澈。',
            3: '石拱门长出成片海带林，阳光照进清澈浅海！',
            4: '寒武纪生命大爆发：五彩珊瑚礁盛开，三叶虫与奇虾游入海湾！',
            5: '岸边断崖长出苔藓与远古蕨类，绿洲海岸已适合智慧生命登陆！'
          };
          if (msgs[liveNum]) addLog(msgs[liveNum], 'milestone');
          lastLiveEpochNum = liveNum;
          sceneEpochOverride = 0;
          epochTransitionFlash = 1.0;
          const btn = document.getElementById('btnCycleSceneEpoch');
          if (btn) btn.textContent = '环境: 实时';
        } else if (liveNum < lastLiveEpochNum) {
          lastLiveEpochNum = liveNum;
        }

        if (sceneEpochOverride === 0) {
          if (state.activeCrisis === 'oxidation') {
            return { num: 3, mapKey: 'map_crisis_oxygen', label: '危机 · 氧毒藻华海', crisis: 'oxidation' };
          }
          if (state.activeCrisis === 'snowball') {
            return { num: 3, mapKey: 'map_crisis_snowball', label: '危机 · 全球冰封海', crisis: 'snowball' };
          }
        }

        const effNum = sceneEpochOverride > 0 ? sceneEpochOverride : liveNum;
        const table = {
          1: { num: 1, mapKey: 'map_ep1_hadean',      label: '冥古宙 · 荒芜原始海', crisis: null },
          2: { num: 2, mapKey: 'map_ep2_archean',     label: '太古宙 · 叠层石浅海', crisis: null },
          3: { num: 3, mapKey: 'map_ep3_proterozoic', label: '元古宙 · 海藻阳光海', crisis: null },
          4: { num: 4, mapKey: 'map_ep4_cambrian',    label: '寒武纪 · 五彩珊瑚海', crisis: null },
          5: { num: 5, mapKey: 'map_ep5_devonian',    label: '泥盆纪 · 绿洲海岸',   crisis: null }
        };
        return table[effNum] || table[1];
      }

      function getOrganismStageLabel() {
        const s = state.structures;
        if (previewSpecies3D || state.speciesFinalized) {
          const spId = previewSpecies3D
            ? (state.selectedSpeciesId || 'homo_sapiens')
            : (state.speciesFinalized && state.speciesFinalized.speciesId ? state.speciesFinalized.speciesId : 'homo_sapiens');
          const sp = SPECIES_CATALOG.find(x => x.id === spId) || SPECIES_CATALOG[0];
          const g = GENERA.find(x => x.id === sp.genusId) || GENERA[0];
          return `${sp.name} (${g.shortName})`;
        }
        if (state.techs.nervous_system || state.techs.sentience) return '早期四足鱼';
        if (state.techs.multicellular || (s.colony || 0) > 0) {
          if (hasMut('radial')) return '辐射触手水母体';
          if (hasMut('bilateral')) return '分节脊索虫';
          return '多细胞团簇';
        }
        if (state.techs.eukaryote || (s.nucleus || 0) > 0 || (s.mitochondria || 0) > 0) {
          if (hasMut('phagocytosis')) return '捕食真核细胞';
          if (hasMut('chemosynthesis')) return '化能真核细胞';
          return '真核大细胞';
        }
        if (state.techs.rna_translation || state.techs.nucleic_replication || (s.ribosome || 0) > 0) {
          return hasMut('silicate_wall') ? '硅甲原核菌' : '原核古菌';
        }
        if ((s.membrane || 0) > 0 || state.techs.lipid_vesicle) {
          if (hasMut('silicate_wall')) return '硅壳囊泡';
          if (hasMut('fluid_membrane')) return '柔膜囊泡';
          return '原初脂质泡';
        }
        return '裸露 RNA 团';
      }

      function getHeroWorldPos() {
        const showSpecies = previewSpecies3D || !!state.speciesFinalized;
        if (!showSpecies) return { x: 195, y: 131 };
        const spId = previewSpecies3D
          ? (state.selectedSpeciesId || 'homo_sapiens')
          : (state.speciesFinalized && state.speciesFinalized.speciesId ? state.speciesFinalized.speciesId : 'homo_sapiens');
        if (spId === 'octigoran' || spId === 'chlorosalamander') return { x: 196, y: 131 };
        if (spId === 'corvid' || spId === 'pterosaur') return { x: 250, y: 84 };
        return { x: 279, y: 91 }; // Sunlit golden sandy beach cove in 416x234!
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
          // 标准视窗：高度不超过屏幕高度的 56%，避免把下方面板挤没
          maxH = Math.max(200, Math.min(window.innerHeight * 0.56, 680));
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

      function syncOrganism3DVoxels() {
        const showSpecies = previewSpecies3D || !!state.speciesFinalized;
        const shownSpeciesId = previewSpecies3D
          ? (state.selectedSpeciesId || 'homo_sapiens')
          : (state.speciesFinalized && state.speciesFinalized.speciesId ? state.speciesFinalized.speciesId : 'homo_sapiens');

        const prevBanner = document.getElementById('speciesPreviewBanner');
        if (prevBanner) {
          prevBanner.classList.toggle('hidden', !previewSpecies3D);
          prevBanner.classList.toggle('flex', previewSpecies3D);
          if (previewSpecies3D) {
            const spDef = SPECIES_CATALOG.find(x => x.id === shownSpeciesId) || SPECIES_CATALOG[0];
            document.getElementById('speciesPreviewLabel').textContent = spDef.name;
          }
        }
        const fMin = document.getElementById('focusBtnMineral');
        const fShr = document.getElementById('focusBtnShore');
        if (fMin) fMin.classList.toggle('hidden', !state.unlockedRes.protein);
        if (fShr) fShr.classList.toggle('hidden', !state.unlockedRes.biomass);

        const epInfo = getSceneEpochInfo();
        const epBadge = document.getElementById('sceneEpochBadge');
        if (epBadge) {
          epBadge.textContent = (sceneEpochOverride > 0 ? '预览：' : '环境：') + epInfo.label;
          epBadge.className = 'shrink-0 px-1.5 py-0.5 rounded text-[10px] font-semibold ' + (
            epInfo.crisis === 'oxidation' ? 'bg-rose-700 text-white' :
            epInfo.crisis === 'snowball'  ? 'bg-sky-700 text-white' :
            sceneEpochOverride > 0        ? 'bg-amber-700 text-white' :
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
        const ix = Math.round(cx), iy = Math.round(cy);
        const irx = Math.max(2, Math.round(rx)), iry = Math.max(1, Math.round(ry));
        ctx.fillStyle = 'rgba(10, 26, 34, 0.32)';
        for (let dy = -iry; dy <= iry; dy++) {
          const span = Math.round(irx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (iry * iry + 0.2))));
          for (let dx = -span; dx <= span; dx++) {
            // Bayer-dithered outer shadow rim so shadow looks hand-pixeled!
            const edgeDist = (dx * dx) / (span * span + 1);
            if (edgeDist < 0.65 || BAYER4[(iy + dy) & 3][(ix + dx) & 3] < 0.5) {
              ctx.fillRect(ix + dx, iy + dy, 1, 1);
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
      function drawBayerSunbeams(ctx, t, intensity = 0.38) {
        ctx.fillStyle = 'rgba(224, 255, 248, 0.28)';
        const beams = [
          { x0: 158, w: 22, len: 74, ph: 0.0 },
          { x0: 204, w: 28, len: 86, ph: 1.6 },
          { x0: 248, w: 18, len: 64, ph: 3.1 }
        ];
        for (let bi = 0; bi < beams.length; bi++) {
          const b = beams[bi];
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
        const dw = Math.max(4, Math.round(w));
        const dh = Math.max(4, Math.round(h));
        const x0 = Math.round(cx - dw * 0.5);
        const y0 = Math.round(cy - dh * 0.5);
        ctx.save();
        if (alpha < 1) ctx.globalAlpha = alpha;
        if (flipX) {
          ctx.translate(Math.round(cx), y0);
          ctx.scale(-1, 1);
          ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
        } else {
          ctx.drawImage(img, x0, y0, dw, dh);
        }
        ctx.restore();
      }

      function drawSwimmingSpritePx(ctx, img, cx, cy, w, h, t, freq, ampPx, flipX = false) {
        if (!img || !img.complete || !img.naturalWidth) return;
        const dw = Math.max(6, Math.round(w));
        const dh = Math.max(4, Math.round(h));
        const slices = Math.min(14, Math.max(6, Math.round(dw / 4)));
        const sw = img.naturalWidth / slices;
        const sliceW = dw / slices;
        ctx.save();
        ctx.translate(Math.round(cx), Math.round(cy));
        if (flipX) ctx.scale(-1, 1);
        for (let i = 0; i < slices; i++) {
          const u = i / (slices - 1);
          const tailAmp = (1 - u * 0.72) * ampPx;
          const wy = Math.round(Math.sin(t * freq - u * 3.6) * tailAmp);
          const dx = Math.round(-dw * 0.5 + i * sliceW);
          const nextDx = Math.round(-dw * 0.5 + (i + 1) * sliceW);
          const colW = Math.max(1, nextDx - dx);
          ctx.drawImage(img, i * sw, 0, sw, img.naturalHeight, dx, Math.round(-dh * 0.5) + wy, colW, dh);
        }
        ctx.restore();
      }

      /* =====================================================================
       * 7-STAGE ASEPRITE CEL-SHADED + BAYER-DITHERED EVOLVING ORGANISM!
       * ===================================================================== */
      function drawEvolvingPixelOrganism(ctx, cx, cy, t, recoilBoost) {
        const s = state.structures;
        const showSpecies = previewSpecies3D || !!state.speciesFinalized;
        const shownSpeciesId = previewSpecies3D
          ? (state.selectedSpeciesId || 'homo_sapiens')
          : (state.speciesFinalized && state.speciesFinalized.speciesId ? state.speciesFinalized.speciesId : 'homo_sapiens');
        const isVertebrate = !!state.techs.nervous_system || !!state.techs.sentience;
        const isMulti = !!state.techs.multicellular || (s.colony || 0) > 0;
        const isEuk = !!state.techs.eukaryote || (s.nucleus || 0) > 0 || (s.mitochondria || 0) > 0;
        const isProk = !!state.techs.rna_translation || !!state.techs.nucleic_replication || (s.ribosome || 0) > 0;
        const hasMembrane = (s.membrane || 0) > 0 || !!state.techs.lipid_vesicle;
        const bob = Math.round(Math.sin(t * 2.2) * 2.2);

        // STAGE 6: 12 Playable PixelOE + Sel-Out Species (48x48)!
        if (showSpecies) {
          const isAq = shownSpeciesId === 'octigoran' || shownSpeciesId === 'chlorosalamander';
          const isFly = shownSpeciesId === 'corvid' || shownSpeciesId === 'pterosaur';
          const spImg = IMG_POOL[shownSpeciesId];
          const py = cy + (isFly ? Math.round(Math.sin(t * 3.2) * 3.5) : (isAq ? bob : Math.round(Math.sin(t * 2.4) * 1.0)));
          drawPixelOvalShadow(ctx, cx, cy + (isFly ? 24 : 21), 15, 4);
          if (isAq) {
            ctx.fillStyle = 'rgba(204, 251, 241, 0.65)';
            const rw = 18 + Math.round(Math.sin(t * 2.4) * 3);
            ctx.fillRect(Math.round(cx - rw), Math.round(cy + 16), rw * 2, 1);
          }
          if (spImg && spImg.complete && spImg.naturalWidth) {
            const dw = Math.round(spImg.naturalWidth * recoilBoost);
            const dh = Math.round(spImg.naturalHeight * recoilBoost);
            if (isAq || isFly) {
              drawSwimmingSpritePx(ctx, spImg, cx, py, dw, dh, t, 3.6, 1.4, false);
            } else {
              drawCrispSpritePx(ctx, spImg, cx, py, dw, dh, false, 1);
            }
          }
          return;
        }

        // STAGE 5: Cambrian Early Tetrapod Fish (68x38 PixelOE Tiktaalik + Fry + Neural Impulses!)
        if (isVertebrate) {
          drawPixelOvalShadow(ctx, cx, cy + 21, 22, 5);
          const visFry = Math.min(4, s.colony || 0);
          for (let fi = 0; fi < visFry; fi++) {
            const fx = cx - 36 - (fi % 2) * 12 + Math.sin(t * 2.2 + fi) * 3;
            const fy = cy - 11 + fi * 8 + Math.cos(t * 2.7 + fi) * 2;
            drawSwimmingSpritePx(ctx, IMG_POOL.tiktaalik, fx, fy, 26, 15, t + fi, 6.2, 1.2, false);
          }
          const tikSc = (state.techs.sentience ? 1.08 : 1.0) * recoilBoost;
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
        if (isMulti) {
          const py = cy + bob;
          drawPixelOvalShadow(ctx, cx, cy + 22, 19, 5);

          if (hasMut('radial')) {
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

          if (hasMut('bilateral')) {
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
          const nCells = Math.min(8, 3 + (s.colony || 1));
          const colR = 13 + Math.min(5, s.colony || 1);
          drawPixelRing(ctx, cx, py, colR + 5, '#5eead4');
          for (let ci = 0; ci < nCells; ci++) {
            const ang = t * 0.5 + (ci / nCells) * Math.PI * 2;
            const dcx = cx + Math.cos(ang) * (colR * 0.64);
            const dcy = py + Math.sin(ang) * (colR * 0.56);
            drawCelPixelSphere(ctx, dcx, dcy, 6, '#99f6e4', '#2dd4bf', '#0f766e', '#0c2832');
            pxDot(ctx, dcx - 1, dcy - 1, '#7c3aed', 3, 3);
            pxDot(ctx, dcx, dcy - 1, '#f5d0fe', 1, 1);
            const cilX = dcx + Math.cos(ang + Math.sin(t * 9 + ci) * 0.3) * 8;
            const cilY = dcy + Math.sin(ang + Math.sin(t * 9 + ci) * 0.3) * 8;
            pxDot(ctx, cilX, cilY, '#ccfbf1', 2, 1);
          }
          drawCelPixelSphere(ctx, cx, py, 7, '#ccfbf1', '#14b8a6', '#115e59', '#0c2832');
          drawCelPixelSphere(ctx, cx, py, 3, '#f5d0fe', '#8b5cf6', '#581c87', '#2e1065');
          return;
        }

        // STAGE 0: Naked Primordial RNA Double-Helix Cluster (Before Membrane!)
        if (!hasMembrane) {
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
        const R = baseR * recoilBoost;
        drawPixelOvalShadow(ctx, cx, cy + R + 6, R * 0.85, 4);

        // (A) Outlined Pixel Whip Flagella & Cilia
        if ((s.flagellum || 0) > 0 || state.techs.motility) {
          const nFlag = Math.min(4, Math.max(1, s.flagellum || 1));
          for (let fi = 0; fi < nFlag; fi++) {
            const yOff = (fi - (nFlag - 1) * 0.5) * 5;
            for (let seg = 0; seg < 14; seg++) {
              const fx = cx - R - seg * 2.0;
              const fy = py + yOff + Math.sin(t * 9.5 - seg * 0.55 + fi * 1.4) * (1.4 + seg * 0.28);
              pxDot(ctx, fx, fy - 1, '#0c2832', 2, 3);
              pxDot(ctx, fx, fy, seg % 2 === 0 ? '#99f6e4' : '#14b8a6', 2, 1);
            }
          }
          if ((s.flagellum || 0) >= 3) {
            for (let ci = 0; ci < 12; ci++) {
              const ca = (ci / 12) * Math.PI * 2 + Math.sin(t * 10 + ci) * 0.12;
              pxDot(ctx, cx + Math.cos(ca) * (R + 2), py + Math.sin(ca) * (R + 2), '#ccfbf1', 2, 1);
            }
          }
        }

        // (B) Chemosynthesis Energy Stream from Hydrothermal Vents
        if (hasMut('chemosynthesis')) {
          for (let k = 0; k < 7; k++) {
            const prog = ((t * 0.65 + k / 7) % 1);
            const ex = 104 + prog * (cx - 104 - R);
            const ey = 96 + prog * (py - 96) + Math.sin(prog * 9 + t * 4) * 4;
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
            return R + Math.sin(ang * 3 + t * 3.6) * 2.2 + Math.cos(ang * 2 - t * 2.4) * 1.4;
          }
          return R + Math.sin(ang * 2 + t * 2.6) * 0.6;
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

        // Phagocytosis Chomping Outlined Pseudopod Jaws!
        if (hasMut('phagocytosis')) {
          const jawOpen = 0.25 + Math.abs(Math.sin(t * 4.2)) * 0.42;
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
            const ha = t * 1.6 + (k / 8) * Math.PI * 2;
            pxDot(ctx, cx + Math.cos(ha) * (R + 3), py + Math.sin(ha) * (R + 3), k % 2 === 0 ? '#fde047' : '#67e8f9', 2, 2);
          }
        }

        // (D) Outlined Cel-Shaded Internal Organelles!
        // 1. Emerald Metabolic Organelles (细胞器)
        const nOrg = Math.min(6, s.organelle || 0);
        for (let oi = 0; oi < nOrg; oi++) {
          const oa = t * 0.9 + oi * 1.05;
          const orad = R * (0.48 + (oi % 2) * 0.14);
          const ox = Math.round(cx + Math.cos(oa) * orad);
          const oy = Math.round(py + Math.sin(oa) * orad);
          pxDot(ctx, ox - 1, oy - 1, '#064e3b', 4, 4);
          pxDot(ctx, ox, oy, '#4ade80', 2, 2);
          pxDot(ctx, ox, oy, '#dcfce7', 1, 1);
        }

        // 2. Orange Ribosome Granules (核糖体)
        const nRibo = Math.min(7, s.ribosome || (state.techs.rna_translation ? 2 : 0));
        for (let ri = 0; ri < nRibo; ri++) {
          const ra = -t * 0.7 + ri * 0.92 + 0.5;
          const rrad = R * (0.36 + (ri % 3) * 0.14);
          pxDot(ctx, cx + Math.cos(ra) * rrad, py + Math.sin(ra) * rrad, ri % 2 === 0 ? '#fb923c' : '#fde047', 2, 1);
        }

        // 3. Outlined Orange Bean Mitochondria with Yellow Pixel Cristae (线粒体)
        const nMito = Math.min(5, s.mitochondria || (state.techs.aerobic_respiration ? 1 : 0));
        for (let mi = 0; mi < nMito; mi++) {
          const ma = t * 0.65 + (mi / Math.max(1, nMito)) * Math.PI * 2;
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
            const da = t * 1.1 + (d / 10) * Math.PI * 2;
            pxDot(ctx, cx + Math.cos(da) * 5.0, py + Math.sin(da) * 4.2, d % 2 === 0 ? '#fbbf24' : '#fef08a', 2, 1);
          }
        } else {
          for (let rx = -6; rx <= 6; rx++) {
            pxDot(ctx, cx + rx, py + Math.sin(t * 4 + rx * 0.6) * 2.5, rx % 2 === 0 ? '#67e8f9' : '#fde047', 1, 2);
          }
        }

        // Crisp specular highlight arc on outer membrane
        pxDot(ctx, cx - Math.round(R * 0.50), py - Math.round(R * 0.58), '#ffffff', 3, 1);
        pxDot(ctx, cx - Math.round(R * 0.62), py - Math.round(R * 0.45), '#ffffff', 1, 2);

        // 5. External Patrolling Emerald Lysosome Defense Orbs (溶酶体)
        const visLyso = Math.min(4, s.lysosome || 0);
        for (let li = 0; li < visLyso; li++) {
          const la = -t * 1.55 + (li / Math.max(1, visLyso)) * Math.PI * 2;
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
        nbHi: hexU32('#7fcfc0'), nbLo: hexU32('#5fb3a5'), nbEdge: hexU32('#d5f7ef')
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

      // 细胞轮廓（归一化半径）：硅质硬壳 = 八角晶壳；柔软薄皮 = 缓慢蠕动
      function cellShapeEdge(ang, t) {
        if (hasMut('silicate_wall')) {
          const seg = Math.PI / 4;
          const a = ((ang % seg) + seg) % seg - seg / 2;
          return 0.97 / Math.cos(a);
        }
        if (hasMut('fluid_membrane')) {
          return 1 + Math.sin(ang * 3 + t * 1.8) * 0.035 + Math.cos(ang * 5 - t * 1.3) * 0.02;
        }
        return 1 + Math.sin(ang * 2 + t * 1.2) * 0.012;
      }

      // 细胞膜上某个角度的像素坐标；inset > 0 往里缩，< 0 往外推
      function cellEdgePoint(ang, t, inset) {
        const e = cellShapeEdge(ang, t);
        const c = Math.cos(ang), s = Math.sin(ang);
        const localR = Math.hypot(c * CELL_RX, s * CELL_RY);
        const k = e - (inset || 0) / localR;
        return { x: CELL_CX + c * CELL_RX * k, y: CELL_CY + s * CELL_RY * k };
      }

      // 在细胞内取一个固定的随机位置（同一序号每帧位置不变），尽量避开细胞核
      function cellSpot(i, salt, rMin, rMax, avoid) {
        let p = null;
        for (let tries = 0; tries < 8; tries++) {
          const u = cellHash(i * 7 + tries * 131, salt);
          const v = cellHash(i * 13 + tries * 71, salt + 101);
          const r = Math.sqrt(rMin * rMin + u * (rMax * rMax - rMin * rMin));
          const a = v * Math.PI * 2;
          p = { x: CELL_CX + Math.cos(a) * CELL_RX * r, y: CELL_CY + Math.sin(a) * CELL_RY * r, a };
          if (!avoid || Math.hypot((p.x - avoid.x) * 0.9, p.y - avoid.y) > avoid.r) return p;
        }
        return p;
      }

      function getCellFeatures() {
        const s = state.structures;
        const showSpecies = previewSpecies3D || !!state.speciesFinalized;
        const isVert = !!state.techs.nervous_system || !!state.techs.sentience;
        const isMulti = !!state.techs.multicellular || (s.colony || 0) > 0;
        const isEuk = !!state.techs.eukaryote || (s.nucleus || 0) > 0 || (s.mitochondria || 0) > 0;
        const isProk = !!state.techs.rna_translation || !!state.techs.nucleic_replication || (s.ribosome || 0) > 0;
        const hasMembrane = (s.membrane || 0) > 0 || !!state.techs.lipid_vesicle;
        return { s, showSpecies, isVert, isMulti, isEuk, isProk, hasMembrane };
      }

      function getCellViewTitle() {
        const f = getCellFeatures();
        if (f.showSpecies) return `${getActiveSpeciesDef().name}的身体细胞`;
        if (f.isVert) return '四足鱼的身体细胞';
        if (f.isMulti) return '多细胞生物的一个细胞';
        if (f.isEuk) return '真核细胞';
        if (f.isProk) return '原核细胞';
        if (f.hasMembrane) return '原始脂质泡';
        return '原始汤（还没有细胞膜）';
      }

      // 背景层：海水 + 相邻细胞 + 磷脂双层膜 + 细胞质（逐像素 Bayer 抖动，写入 ImageData）
      function paintCellBackdrop(t, f) {
        if (!cellBgImage) {
          cellBgImage = cCtx.createImageData(WORLD_W, WORLD_H);
          cellBgBuf = new Uint32Array(cellBgImage.data.buffer);
        }
        const P = CELL_PAL;
        const buf = cellBgBuf;
        const silicate = hasMut('silicate_wall');
        const layers = 1 + Math.min(3, Math.floor((f.s.membrane || 0) / 5));
        const memBand = 1 + layers * 2;
        const nbCount = f.isMulti ? Math.min(CELL_NEIGHBORS.length, Math.max(1, f.s.colony || 1)) : 0;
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
            if (f.hasMembrane && d > 0.82 && d < 1.2) edge = cellShapeEdge(Math.atan2(ny, nx), t);
            if (!f.hasMembrane || d > edge) {
              for (let k = 0; k < nbCount; k++) {
                const nb = CELL_NEIGHBORS[k];
                const ddx = x - nb.x, ddy = y - nb.y;
                const d2 = ddx * ddx + ddy * ddy;
                if (d2 <= nb.r * nb.r) {
                  const dd = Math.sqrt(d2);
                  const kk = nb.r - dd;
                  if (kk < 1) col = P.outline;
                  else if (kk < 3) col = P.nbEdge;
                  else if (kk < 4) col = P.inner;
                  else col = (bay > 0.5 + (dd / nb.r - 0.6)) ? P.nbHi : P.nbLo;
                  break;
                }
              }
              if (!col) {
                const v = 1 - y / WORLD_H + (bay - 0.5) * 0.3;
                col = v > 0.68 ? P.waterC : (v > 0.36 ? P.waterB : P.waterA);
              }
            } else {
              const inv = d > 0.0001 ? 1 / d : 0;
              const localR = d > 0.0001 ? Math.hypot(nx * inv * CELL_RX, ny * inv * CELL_RY) : CELL_RY;
              const k = (edge - d) * localR;
              if (k < 1) col = P.outline;
              else if (k < memBand) {
                const row = Math.floor(k - 1);
                col = (row % 2 === 0) ? (silicate ? P.siHead : P.head) : (silicate ? P.siTail : P.tail);
              } else if (k < memBand + 1) col = P.inner;
              else {
                const lit = (-0.5 * nx - 0.75 * ny) * 0.32 + 0.56 - Math.max(0, d - 0.72) * 0.9 + (bay - 0.5) * 0.24;
                col = lit > 0.72 ? P.cytoHi : (lit > 0.47 ? P.cytoMid : (lit > 0.24 ? P.cytoLo : P.cytoDeep));
              }
            }
            buf[rowBase + x] = col;
          }
        }
        cCtx.putImageData(cellBgImage, 0, 0);
        return { layers, memBand, nbCount };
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

        // —— 海水里漂浮的小颗粒 ——
        for (let i = 0; i < 26; i++) {
          const px = (cellHash(i, 3) * WORLD_W + t * (3 + cellHash(i, 4) * 5)) % WORLD_W;
          const py = cellHash(i, 5) * WORLD_H + Math.sin(t * 0.7 + i) * 3;
          const nx = (px - CELL_CX) / CELL_RX, ny = (py - CELL_CY) / CELL_RY;
          if (f.hasMembrane && nx * nx + ny * ny < 1.15) continue;
          pxDot(cCtx, px, py, i % 4 === 0 ? '#99f6e4' : 'rgba(204, 251, 241, 0.45)', 1, 1);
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

        // —— 细胞外：相邻细胞的连接点 ——
        for (let k = 0; k < mem.nbCount; k++) {
          const nb = CELL_NEIGHBORS[k];
          const a = Math.atan2((nb.y - CELL_CY) / CELL_RY, (nb.x - CELL_CX) / CELL_RX);
          for (let j = -1; j <= 1; j++) {
            const p = cellEdgePoint(a + j * 0.06, t, -1);
            pxDot(cCtx, p.x - 1, p.y - 1, '#0c2832', 3, 3);
            pxDot(cCtx, p.x, p.y, '#fde047', 1, 1);
          }
          addHit('colony', Math.max(14, Math.min(WORLD_W - 14, nb.x)), Math.max(14, Math.min(WORLD_H - 14, nb.y)), 16);
        }

        // —— 神经纤维（顶部穿过，电脉冲来回跑） ——
        if ((s.neural || 0) > 0) {
          const yAt = (x) => 12 + Math.sin(x * 0.025 + 0.6) * 6;
          for (let x = 0; x < WORLD_W; x++) {
            const y = yAt(x);
            pxDot(cCtx, x, y - 2, '#0c2832', 1, 5);
            pxDot(cCtx, x, y - 1, (Math.floor(x / 14) % 2) ? '#fef3c7' : '#fde68a', 1, 3);
          }
          const tip = cellEdgePoint(-Math.PI / 2 - 0.3, t, -1);
          const bx = tip.x, by0 = yAt(tip.x);
          for (let y = Math.round(by0); y <= tip.y; y++) {
            pxDot(cCtx, bx - 1 + Math.sin(y * 0.4) * 1, y, '#0c2832', 3, 1);
            pxDot(cCtx, bx + Math.sin(y * 0.4) * 1, y, '#fde68a', 1, 1);
          }
          const nPulse = Math.min(8, s.neural);
          for (let i = 0; i < nPulse; i++) {
            const px = (t * 70 + i * (WORLD_W / nPulse)) % WORLD_W;
            pxDot(cCtx, px - 1, yAt(px) - 2, '#5eead4', 4, 3);
            pxDot(cCtx, px, yAt(px) - 1, '#ffffff', 2, 1);
          }
          addHit('neural', 70, yAt(70), 9);
          addHit('neural', bx, (by0 + tip.y) / 2, 7);
        }

        // —— 鞭毛（左侧）与纤毛（一圈） ——
        const nFlag = Math.min(6, (s.flagellum || 0) || (state.techs.motility ? 1 : 0));
        for (let fi = 0; fi < nFlag; fi++) {
          const baseAng = Math.PI + (fi - (nFlag - 1) / 2) * 0.16;
          const bp = cellEdgePoint(baseAng, t, 0);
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
        if ((s.flagellum || 0) >= 3) {
          for (let ci = 0; ci < 56; ci++) {
            const a = (ci / 56) * Math.PI * 2;
            if (Math.cos(a) < -0.9) continue;
            const p0 = cellEdgePoint(a, t, -1);
            const sw = Math.sin(t * 9 + ci * 0.8) * 0.35;
            for (let k = 1; k <= 4; k++) {
              pxDot(cCtx, p0.x + Math.cos(a + sw) * k, p0.y + Math.sin(a + sw) * k, k > 2 ? '#ccfbf1' : '#5eead4', 1, 1);
            }
          }
        }

        // —— 硅质硬壳的晶刺 ——
        if (hasMut('silicate_wall')) {
          for (let k = 0; k < 8; k++) {
            const a = (k / 8) * Math.PI * 2;
            const p0 = cellEdgePoint(a, t, 0);
            const ca = Math.cos(a), sa = Math.sin(a);
            for (let sp = 1; sp <= 7; sp++) pxDot(cCtx, p0.x + ca * sp - 1, p0.y + sa * sp - 1, '#0c2832', 3, 3);
            for (let sp = 1; sp <= 7; sp++) pxDot(cCtx, p0.x + ca * sp, p0.y + sa * sp, sp > 4 ? '#ffffff' : '#a5f3fc', 1, 1);
          }
        }

        // —— 海底化能：从左边热泉方向流进来的能量 ——
        if (hasMut('chemosynthesis')) {
          for (let k = 0; k < 10; k++) {
            const prog = (t * 0.5 + k / 10) % 1;
            const ex = prog * 46;
            const ey = CELL_CY + 38 + Math.sin(prog * 9 + t * 4) * 4;
            pxDot(cCtx, ex, ey, k % 2 === 0 ? '#fde047' : '#5eead4', 2, 1);
          }
        }

        // —— 来袭病毒趴在细胞膜外（方向与海洋里病毒的位置一致） ——
        cellView.phagePos = null;
        if (predator.active) {
          const hp = getHeroWorldPos();
          const a = Math.atan2((predator.y - hp.y) / CELL_RY, (predator.x - hp.x) / CELL_RX);
          const p = cellEdgePoint(a, t, -14);
          const bob = Math.sin(t * 5) * 1.5;
          const sc = 1 + predator.hitFlash * 0.15;
          drawCrispSpritePx(cCtx, IMG_POOL.phage, p.x, p.y + bob, 24 * sc, 28 * sc, false, 1);
          cellView.phagePos = { x: p.x, y: p.y };
          addHit('phage', p.x, p.y, 14);
        }

        // —— 细胞内部 ——
        const nucR = f.isEuk ? 20 + Math.min(12, Math.floor((s.nucleus || 1) * 1.6)) : 0;
        const NX = CELL_CX + 10, NY = CELL_CY + 2;
        const avoid = f.isEuk ? { x: NX, y: NY, r: nucR + 20 } : (f.isProk ? { x: CELL_CX, y: CELL_CY, r: 30 } : null);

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

        // 游离核糖体
        for (let k = riboOnEr; k < riboTotal; k++) {
          const p = cellSpot(k, 17, 0.12, 0.86, avoid);
          const px = p.x + Math.sin(t * 0.6 + k * 1.3) * 1.5, py = p.y + Math.cos(t * 0.5 + k) * 1.5;
          pxDot(cCtx, px - 1, py - 1, '#7c2d12', 2, 2);
          pxDot(cCtx, px - 1, py - 1, '#fb923c', 1, 1);
          addHit('ribosome', px, py, 2.5);
        }

        // RNA 片段：RNA 存得越多，细胞里漂得越多
        const nRna = 2 + Math.round(rnaFill * (f.isEuk ? 6 : 9));
        for (let i = 0; i < nRna; i++) {
          const p = cellSpot(i, 29, 0.2, 0.7, avoid);
          const q = drawRnaStrand(cCtx, p.x, p.y, t, i + 3, 1.1);
          addHit('rna_strand', q.x, q.y, 6);
        }

        // 线粒体 + 周围冒出的 ATP 火花
        const nMito = Math.min(16, (s.mitochondria || 0) || (state.techs.aerobic_respiration ? 1 : 0));
        const atpFill = state.unlockedRes.atp ? clamp01((state.resources.atp || 0) / Math.max(1, caps.atp)) : 0;
        for (let i = 0; i < nMito; i++) {
          const p = cellSpot(i, 53, 0.32, 0.78, avoid);
          const mx = p.x + Math.sin(t * 0.3 + i) * 2, my = p.y + Math.cos(t * 0.25 + i) * 1.5;
          const ang = cellHash(i, 54) * Math.PI + Math.sin(t * 0.3 + i) * 0.25;
          drawPixelCapsule(cCtx, mx, my, 18, 5, ang, '#fed7aa', '#fb923c', '#c2410c', '#431407', '#fef08a');
          const nSpark = Math.round(atpFill * 3);
          for (let k = 0; k < nSpark; k++) {
            const sa = t * 2.2 + k * 2.1 + i;
            if (Math.sin(t * 6 + k + i) > 0.1) pxDot(cCtx, mx + Math.cos(sa) * 11, my + Math.sin(sa) * 7, '#fde047', 2, 1);
          }
          addHit('mitochondria', mx, my, 8);
        }

        // 细胞器（吸收养分的绿色小泡）
        const nOrg = Math.min(24, s.organelle || 0);
        for (let i = 0; i < nOrg; i++) {
          const p = cellSpot(i, 37, 0.18, 0.84, avoid);
          const ox = p.x + Math.sin(t * 0.5 + i * 1.7) * 2.5, oy = p.y + Math.cos(t * 0.45 + i) * 2;
          const r = i % 3 === 0 ? 5 : 4;
          drawCelPixelSphere(cCtx, ox, oy, r, '#ecfccb', '#86efac', '#16a34a', '#052e16');
          pxDot(cCtx, ox - 1, oy - 2, '#ffffff', 1, 1);
          addHit('organelle', ox, oy, r + 1);
        }

        // 吞食猎物：食物泡里关着一个小细菌
        if (hasMut('phagocytosis')) {
          const fx = CELL_CX - 78, fy = CELL_CY + 34;
          drawCelPixelSphere(cCtx, fx, fy, 11, '#fef9c3', '#fde68a', '#eab308', '#713f12');
          drawPixelCapsule(cCtx, fx, fy, 11, 3, t * 0.4, '#bbf7d0', '#4ade80', '#166534', '#052e16', null);
          addHit('food_vacuole', fx, fy, 11);
        }
        // 海底化能：储能的硫粒
        if (hasMut('chemosynthesis')) {
          for (let k = 0; k < 6; k++) {
            const p = cellEdgePoint(Math.PI * 0.75 + k * 0.12, t, mem.memBand + 6);
            drawCelPixelSphere(cCtx, p.x, p.y, 2, '#fef9c3', '#facc15', '#a16207', '#422006');
            if (k === 0) addHit('chemo', p.x, p.y, 5);
          }
        }

        // 溶酶体：沿着细胞膜内侧巡逻
        const nLyso = Math.min(14, s.lysosome || 0);
        for (let i = 0; i < nLyso; i++) {
          const a = t * 0.22 + (i / Math.max(1, nLyso)) * Math.PI * 2;
          const p = cellEdgePoint(a, t, mem.memBand + 9 + Math.sin(t + i) * 2);
          drawCelPixelSphere(cCtx, p.x, p.y, 4, '#ffe4e6', '#fb7185', '#be123c', '#4c0519');
          if (Math.sin(t * 5 + i) > 0.3) pxDot(cCtx, p.x + 1, p.y - 1, '#fff1f2', 1, 1);
          addHit('lysosome', p.x, p.y, 5);
        }

        // 细胞膜上的通道蛋白：细胞膜越多，通道越多
        const nCh = Math.min(36, 4 + (s.membrane || 0) * 2);
        for (let i = 0; i < nCh; i++) {
          const a = (i / nCh) * Math.PI * 2 + 0.13;
          const p = cellEdgePoint(a, t, mem.memBand * 0.5 + 0.5);
          pxDot(cCtx, p.x - 2, p.y - 2, '#0c2832', 4, 4);
          pxDot(cCtx, p.x - 1, p.y - 1, i % 3 === 0 ? '#f59e0b' : '#fb7185', 2, 2);
        }
        reps.membrane = cellEdgePoint(-Math.PI * 0.62, t, -4);

        finishCellFrame(t, dt, hits, reps);
      }

      function finishCellFrame(t, dt, hits, reps) {
        // 指向的细胞器高亮
        const hid = cellView.hoverId;
        if (hid && hid !== 'cytoplasm' && hid !== 'water' && hid !== 'membrane') {
          let n = 0;
          for (let i = 0; i < hits.length && n < 30; i++) {
            const h = hits[i];
            if (h.id !== hid) continue;
            drawPixelRing(cCtx, h.x, h.y, Math.max(3, h.r + 2), Math.sin(t * 8) > 0 ? '#fef08a' : '#ffffff');
            n++;
          }
        }
        // 左上方的柔和暖光（像素抖动，不糊掉描边）
        drawBayerPixelLight(cCtx, 112, 34, 72, 'rgba(255, 249, 219, 0.30)', 0.30);

        // 点击爆点
        const bs = cellView.bursts;
        for (let i = bs.length - 1; i >= 0; i--) {
          const p = bs[i];
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          p.vy += 55 * dt;
          p.life -= dt;
          if (p.life <= 0) { bs.splice(i, 1); continue; }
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
            const score = (h.id === 'phage' ? -1000 : 0) + h.r * 2 + d;
            if (score < bestScore) { bestScore = score; best = h.id; }
          }
        }
        if (best) return best;
        if (!getCellFeatures().hasMembrane) return 'water';
        const nx = (wx - CELL_CX) / CELL_RX, ny = (wy - CELL_CY) / CELL_RY;
        const d = Math.sqrt(nx * nx + ny * ny);
        const edge = cellShapeEdge(Math.atan2(ny, nx), performance.now() * 0.001);
        if (Math.abs(edge - d) * CELL_RY < 5) return 'membrane';
        return d < edge ? 'cytoplasm' : 'water';
      }

      function inspectCellPart(id) {
        if (STRUCTURES.some(d => d.id === id)) { inspectStructure(id); return; }
        const info = {
          nucleoid:     ['拟核 DNA 环', '原核细胞', '原核细胞还没有细胞核，基因是一圈裸露的 DNA 环，直接泡在细胞质里。', '长出细胞核后，DNA 会被包进核里'],
          plasmid:      ['质粒', '小 DNA 环', '额外的小基因环，能在细胞之间互相交换。', '数量随核糖体增加'],
          er:           ['内质网', '真核细胞', '包在细胞核外的一层层膜，上面挂满核糖体，是加工蛋白质的流水线。', '核糖体越多，内质网层数越多'],
          rna_strand:   ['RNA 片段', '资源', '漂在细胞里的遗传小片段。RNA 存得越多，这里漂得越多。', `当前 RNA：${fmt(state.resources.rna || 0)}`],
          food_vacuole: ['食物泡', '吞食猎物', '把吞进来的小细菌包起来，慢慢消化成养分。', '来自突变「吞食猎物」'],
          chemo:        ['硫粒', '海底化能', '储存从热泉化学物质里拿到的能量。', '来自突变「海底化能」'],
          phage:        ['来袭病毒', '敌人', '病毒正趴在细胞膜外，想把自己的基因注射进来！', `点它消灭（剩 ${predator.hp}/${predator.maxHp} 下）`],
          cytoplasm:    ['细胞质', '细胞内部', '细胞里像果冻一样的液体，所有细胞器都泡在里面。', '左键点击：采集 RNA'],
          water:        ['细胞外的海水', '环境', '原始海洋里溶着各种小分子，是生命的原料。', '左键点击：采集 RNA']
        }[id];
        if (info) setInspector(info[0], info[1], info[2], info[3]);
      }

      const cellBadgeEls = {};
      const CELL_BADGE_NAMES = {
        nucleus: '细胞核', ribosome: '核糖体', mitochondria: '线粒体', organelle: '细胞器',
        lysosome: '溶酶体', flagellum: '鞭毛', colony: '相邻细胞', neural: '神经',
        membrane: '细胞膜', nucleoid: '拟核 DNA', er: '内质网', food_vacuole: '食物泡', rna_strand: 'RNA'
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
            const c = s[id];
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
        AudioFX.tap(360, 0.12, 'sine', 0.035);
        setTimeout(() => AudioFX.tap(540, 0.14, 'sine', 0.03), 380);
        syncCellViewOverlay();
      }

      function exitCellView() {
        if (cellView.mode !== 'cell') return;
        cellView.mode = 'exit';
        cellView.prog = 0;
        cellView.hoverId = null;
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
          inspectCellPart(hit);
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
        for (let i = 0; i < count; i++) {
          const ang = (Math.PI * 2 * i) / count + Math.random() * 0.5;
          const spd = 16 + Math.random() * 34;
          target.push({
            x: wx, y: wy,
            vx: Math.cos(ang) * spd,
            vy: Math.sin(ang) * spd - 10,
            sz: i % 3 === 0 ? 2 : 1,
            col: colorHex,
            life: 0.55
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
      const BRINICLES = [
        { x: 300, floorY: 50,  w: 3, seed: 3,  delay: 0 },
        { x: 266, floorY: 106, w: 5, seed: 13, delay: 11 },
        { x: 142, floorY: 150, w: 6, seed: 7,  delay: 5 }
      ];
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

        const epInfo = getSceneEpochInfo();
        const epNum = epInfo.num;
        // Real-clock delta (render may be called extra times on UI events, so don't trust dt here)
        const fxDt = snowFx.lastNow == null ? 0 : Math.max(0, Math.min(0.1, (nowMs - snowFx.lastNow) * 0.001));
        snowFx.lastNow = nowMs;
        const isSnow = epInfo.crisis === 'snowball';
        snowFx.t = isSnow ? Math.min(900, snowFx.t + fxDt) : 0;
        snowFx.coldK = isSnow ? Math.min(1, snowFx.coldK + fxDt / 4) : Math.max(0, snowFx.coldK - fxDt / 4);
        snowFx.frostP = isSnow ? Math.min(1, snowFx.frostP + fxDt / 90) : Math.max(0, snowFx.frostP - fxDt / 5);
        // Cold water: ambient animation runs up to 40% slower
        snowFx.clock = snowFx.clock == null ? nowMs * 0.001 : snowFx.clock + fxDt * (1 - 0.4 * snowFx.coldK);
        const t = snowFx.clock;
        const seasonIdx = state.seasonIdx || 0;

        wCtx.imageSmoothingEnabled = false;
        wCtx.fillStyle = '#143844';
        wCtx.fillRect(0, 0, WORLD_W, WORLD_H);

        // 1. PixelOE + Bayer-Dithered 416x234 Ecological Epoch Base Map!
        const bgImg = IMG_POOL[epInfo.mapKey] || IMG_POOL.map_ep1_hadean;
        if (bgImg && bgImg.complete && bgImg.naturalWidth) {
          wCtx.drawImage(bgImg, 0, 0, WORLD_W, WORLD_H);
        }

        // 2. Dynamic Pixel Water Caustics, Swaying Kelp, Coastal Ferns & Waterfall!
        if (epInfo.crisis !== 'snowball') {
          const rippleCol = epInfo.crisis === 'oxidation'
            ? '#bef264'
            : (epNum === 1 ? 'rgba(153, 246, 228, 0.30)' : 'rgba(224, 255, 250, 0.65)');
          const rippleCount = epNum >= 3 ? 12 : 6;
          wCtx.fillStyle = rippleCol;
          for (let ri = 0; ri < rippleCount; ri++) {
            const rx = Math.round(142 + ((ri * 25 + Math.sin(t * 1.1 + ri) * 10) % 112));
            const ry = Math.round(104 + ((ri * 16 + Math.cos(t * 0.9 + ri * 1.3) * 6) % 68));
            const rw = 5 + Math.round((Math.sin(t * 2.2 + ri) + 1) * 3.5);
            wCtx.fillRect(rx, ry, rw, 1);
          }
        }

        // Subtle Swaying Leafy Seagrass Tips tucked onto Arch & Reef Rocks in Epoch 3+
        if (epNum >= 3 && epInfo.crisis !== 'snowball') {
          const grassTufts = [[138, 114, 0.0], [154, 102, 1.3], [229, 98, 2.1], [268, 152, 0.8]];
          const swayAmp = seasonIdx === 1 ? 2.2 : 1.1;
          for (let gi = 0; gi < grassTufts.length; gi++) {
            const [gx, gy, gph] = grassTufts[gi];
            [-2, 1].forEach((dx0, leafIdx) => {
              for (let s = 0; s < 7; s++) {
                const lx = gx + dx0 + Math.sin(t * 2.4 + gph + leafIdx + s * 0.35) * (s * 0.28 * swayAmp);
                const ly = gy - s;
                pxDot(wCtx, lx, ly, s > 4 ? '#4ade80' : '#15803d', s < 3 ? 2 : 1, 1);
              }
            });
          }
        }

        // Devonian Coastal Swaying Ferns & Wildflowers in Epoch 5
        if (epNum >= 5 && !epInfo.crisis) {
          [[341, 29], [358, 23], [387, 49], [396, 75], [324, 78]].forEach(([fx, fy], idx) => {
            const sway = Math.round(Math.sin(t * 2.0 + idx) * 1);
            pxDot(wCtx, fx + sway, fy, '#4ade80', 2, 2);
            pxDot(wCtx, fx - 1 + sway, fy - 1, '#bef264', 2, 1);
            if (idx % 2 === 0) pxDot(wCtx, fx + 2, fy - 1, '#fef08a', 1, 1);
          });
        }

        // Waterfall Cascade vs Frozen Snowball Icicles (x=363, y=62..110) & Tidepool (348, 121)
        if (epInfo.crisis === 'snowball') {
          [357, 361, 365, 368].forEach((ix, k) => {
            const ih = 10 + (k % 2) * 6;
            wCtx.fillStyle = '#bae6fd';
            wCtx.fillRect(ix, 62, 2, ih);
            pxDot(wCtx, ix, 62 + ih, '#ffffff', 1, 3);
          });
          // Brinicles, far (higher floor point) to near
          for (let i = 0; i < BRINICLES.length; i++) drawBrinicle(wCtx, BRINICLES[i], t);
        } else {
          for (let i = 0; i < waterfallDrops.length; i++) {
            const d = waterfallDrops[i];
            if (!state.paused) d.prog = (d.prog + dt * d.spd) % 1;
            const wy = 62 + d.prog * 48;
            const wx = 363 + d.lane * (0.6 + d.prog * 0.4);
            pxDot(wCtx, wx, wy, d.prog > 0.8 ? '#ffffff' : '#cffafe', 1, 3);
          }
          for (let ri = 0; ri < 2; ri++) {
            const p = (t * 0.55 + ri * 0.5) % 1;
            const rx = Math.round(4 + p * 14);
            const ry = Math.round(2 + p * 6);
            wCtx.fillStyle = `rgba(235, 255, 255, ${(1 - p) * 0.65})`;
            wCtx.fillRect(348 - rx, 121, 2, 1);
            wCtx.fillRect(348 + rx, 121, 2, 1);
            wCtx.fillRect(348 - Math.round(rx * 0.5), 121 - ry, rx, 1);
            wCtx.fillRect(348 - Math.round(rx * 0.5), 121 + ry, rx, 1);
          }
        }

        // 3. Unlockable Landmark: 44x44 PixelOE Crystal Geode at (87, 138)
        if (state.unlockedRes.protein) {
          const gSc = hoveredLandmarkAction === 'protein' ? 1.07 : 1.0;
          drawPixelOvalShadow(wCtx, 87, 155, 16, 4);
          drawCrispSpritePx(wCtx, IMG_POOL.geode, 87, 137, 44 * gSc, 44 * gSc, false, 1);
          for (let si = 0; si < 4; si++) {
            if (Math.sin(t * 4.0 + si * 1.7) > 0.25) {
              const sa = t * 1.1 + si * 1.57;
              pxDot(wCtx, 87 + Math.cos(sa) * 13, 133 + Math.sin(sa * 1.4) * 9, si % 2 === 0 ? '#fef08a' : '#f5d0fe', 2, 1);
            }
          }
        }

        // 4. Epoch-Gated Prehistoric Marine Wildlife!
        if (epNum >= 4) {
          for (let i = 0; i < trilobiteWalkers.length; i++) {
            const tr = trilobiteWalkers[i];
            const ang = t * tr.spd + tr.phase;
            const tx = tr.cx + Math.cos(ang) * tr.rx;
            const ty = tr.cy + Math.sin(ang) * tr.ry;
            drawPixelOvalShadow(wCtx, tx, ty + 5, 7, 2);
            drawCrispSpritePx(wCtx, IMG_POOL.trilobite, tx, ty, 22, 15, -Math.sin(ang) < 0, 1);
          }
        }

        if (epNum >= 3 && epInfo.crisis !== 'snowball') {
          const nFish = epNum >= 4 ? bgFishSchool.length : 2;
          for (let i = 0; i < nFish; i++) {
            const f = bgFishSchool[i];
            if (!state.paused) f.prog = (f.prog + dt * f.spd * (seasonIdx === 1 ? 1.4 : 1.0)) % 1;
            const fx = f.dir > 0 ? (132 + f.prog * 128) : (260 - f.prog * 128);
            const fy = 118 + f.laneY + Math.sin(t * 2.3 + i * 1.4) * 4;
            drawSwimmingSpritePx(wCtx, IMG_POOL[f.kind], fx, fy, 20, 14, t + i, 6.5, 1.0, f.dir < 0);
          }
        }

        if (epNum >= 4) {
          const nx = 182 + Math.sin(t * 0.48) * 28;
          const ny = 85 + Math.sin(t * 1.5) * 4;
          drawCrispSpritePx(wCtx, IMG_POOL.nautiloid, nx, ny, 26, 21, Math.cos(t * 0.48) < 0, 1);

          const ax = 202 + Math.cos(t * 0.42) * 40;
          const ay = 71 + Math.sin(t * 0.84) * 7;
          drawSwimmingSpritePx(wCtx, IMG_POOL.anomalocaris, ax, ay, 34, 26, t, 5.5, 1.4, -Math.sin(t * 0.42) < 0);
        }

        if (epNum >= 3) {
          [[142, 58, 0.0], [251, 52, 2.4]].forEach(([jx0, jy0, jph]) => {
            const jx = jx0 + Math.sin(t * 0.55 + jph) * 6;
            const jy = jy0 + Math.sin(t * 1.45 + jph) * 4;
            const c = 1 + Math.sin(t * 2.6 + jph) * 0.07;
            drawCrispSpritePx(wCtx, IMG_POOL.jellyfish, jx, jy, 26 * c, 35 / c, false, 0.94);
          });
        }

        // 5. Evolving Central Pixel Organism!
        const heroHover = hoveredLandmarkAction === 'cell' ? 1.06 : 1.0;
        const recoilBoost = (cellRecoil > 0 ? (1 + cellRecoil * 0.12) : 1) * heroHover;
        if (cellRecoil > 0) cellRecoil = Math.max(0, cellRecoil - dt * 7);
        const hp = getHeroWorldPos();
        drawEvolvingPixelOrganism(wCtx, hp.x, hp.y, t, recoilBoost);

        // 6. Rising Outlined Pixel Steam/Bubbles
        const ventSpdMult = (epNum === 1 || seasonIdx === 2) ? 1.45 : 1.0;
        for (let i = 0; i < ventBubbles.length; i++) {
          const b = ventBubbles[i];
          if (!state.paused) {
            b.y -= b.vy * ventSpdMult * dt;
            if (b.y < b.oy - 40) {
              b.y = b.oy;
              b.x = b.ox + (Math.random() - 0.5) * 9;
            }
          }
          const bx = b.x + Math.sin(t * 3.0 + b.phase) * 1.5;
          const isSpark = (epNum === 1 || seasonIdx === 2) && b.warm;
          pxDot(wCtx, bx, b.y, isSpark ? '#fb923c' : (b.warm ? '#fde047' : '#e0f2fe'), b.sz, b.sz);
        }

        if (epNum >= 2 && epInfo.crisis !== 'snowball') {
          for (let i = 0; i < reefBubbles.length; i++) {
            const b = reefBubbles[i];
            if (!state.paused) {
              b.y -= b.vy * dt;
              if (b.y < b.oy - 28) {
                b.y = b.oy;
                b.x = b.ox + (Math.random() - 0.5) * 22;
              }
            }
            const bx = b.x + Math.cos(t * 2.4 + b.phase) * 1.2;
            pxDot(wCtx, bx, b.y, epInfo.crisis === 'oxidation' ? '#bef264' : '#ccfbf1', 1, 1);
          }
        }

        // 7. Cel-Shaded Golden Nutrient Pearl & 36x42 PixelOE Bacteriophage!
        if (vesicle.active) {
          const vx = Math.round(vesicle.x);
          const vy = Math.round(vesicle.y + Math.sin(t * 3.8) * 2.5);
          drawPixelOvalShadow(wCtx, vx, vesicle.y + 9, 5, 2);
          drawCelPixelSphere(wCtx, vx, vy, 5, '#fef9c3', '#fbbf24', '#d97706', '#451a03');
          pxDot(wCtx, vx - 2, vy - 2, '#ffffff', 2, 1);
          if (Math.sin(t * 5.0) > 0) pxDot(wCtx, vx + 6, vy - 4, '#fef08a', 2, 1);
        }

        if (predator.active) {
          const py = predator.y + Math.sin(t * 5.0) * 2.2;
          const pScale = (hoveredLandmarkAction === 'phage' ? 1.08 : 1.0) * (1 + predator.hitFlash * 0.14);
          if (predator.hitFlash > 0) predator.hitFlash = Math.max(0, predator.hitFlash - dt * 10);
          drawPixelOvalShadow(wCtx, predator.x, predator.y + 19, 10, 3);
          drawCrispSpritePx(wCtx, IMG_POOL.phage, predator.x, py, 36 * pScale, 42 * pScale, false, 1);
          document.getElementById('badgePhage').textContent = `病毒 (再点 ${predator.hp} 下)`;
        }

        for (let i = burstParticles.length - 1; i >= 0; i--) {
          const p = burstParticles[i];
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          p.vy += 55 * dt;
          p.life -= dt;
          if (p.life <= 0) { burstParticles.splice(i, 1); continue; }
          pxDot(wCtx, p.x, p.y, p.col, p.sz, p.sz);
        }

        // 8. Dynamic Weather Motes (Snowball Ice & Snow / Hadean Volcanic Ash / Ocean Current Plankton)
        if (epInfo.crisis === 'snowball') {
          for (let i = 0; i < envMotes.length; i++) {
            const m = envMotes[i];
            if (!state.paused) {
              m.y = (m.y + m.vy * 1.4 * dt) % WORLD_H;
              m.x = (m.x + Math.sin(t + m.ph) * 6 * dt + WORLD_W) % WORLD_W;
            }
            pxDot(wCtx, m.x, m.y, i % 2 === 0 ? '#ffffff' : '#bae6fd', i % 5 === 0 ? 2 : 1, 1);
          }
        } else if (epNum === 1) {
          for (let i = 0; i < 18; i++) {
            const m = envMotes[i];
            if (!state.paused) {
              m.y = (m.y + m.vy * 0.7 * dt) % WORLD_H;
              m.x = (m.x + 3.5 * dt) % WORLD_W;
            }
            pxDot(wCtx, m.x, m.y, i % 5 === 0 ? '#fb923c' : 'rgba(203, 213, 225, 0.42)', 1, 1);
          }
        } else if (seasonIdx === 1) {
          for (let i = 0; i < 22; i++) {
            const m = envMotes[i];
            if (!state.paused) m.x = (m.x + m.vx * 1.8 * dt) % WORLD_W;
            if (m.y > 50 && m.y < 195) pxDot(wCtx, m.x, m.y, '#99f6e4', 1, 1);
          }
        }

        // 9. Authentic 4x4 Bayer Pixel-Dithered Sunbeams & Point Lights (Keeps 1px Outlines Razor-Sharp!)
        const flicker = 0.86 + 0.14 * Math.sin(t * 4.3);
        const ventStr = ((epNum === 1 || seasonIdx === 2) ? 0.58 : 0.42) * flicker;
        drawBayerPixelLight(wCtx, 50,  85,  24, 'rgba(255, 165, 55, 0.34)', ventStr);
        drawBayerPixelLight(wCtx, 103, 69,  19, 'rgba(255, 175, 65, 0.32)', ventStr);
        drawBayerPixelLight(wCtx, 121, 170, 16, 'rgba(255, 165, 55, 0.32)', ventStr);

        if (epNum >= 3 && epInfo.crisis !== 'snowball') {
          drawBayerSunbeams(wCtx, t, seasonIdx === 0 ? 0.46 : 0.32);
        }
        if (state.unlockedRes.protein) {
          drawBayerPixelLight(wCtx, 87, 137, 22, 'rgba(232, 162, 255, 0.30)', 0.45 + 0.08 * Math.sin(t * 2.8));
        }
        if (vesicle.active) {
          drawBayerPixelLight(wCtx, vesicle.x, vesicle.y, 13, 'rgba(254, 240, 138, 0.40)', 0.55);
        }
        if (predator.active) {
          drawBayerPixelLight(wCtx, predator.x, predator.y, 17, 'rgba(251, 113, 133, 0.34)', 0.48);
        }
        if (hoveredLandmarkAction === 'rna_vent') drawBayerPixelLight(wCtx, 75, 86, 36, 'rgba(254, 215, 102, 0.35)', 0.55);
        else if (hoveredLandmarkAction === 'dna') drawBayerPixelLight(wCtx, 283, 158, 30, 'rgba(153, 246, 228, 0.35)', 0.55);
        else if (hoveredLandmarkAction === 'biomass' && state.unlockedRes.biomass) drawBayerPixelLight(wCtx, 348, 108, 32, 'rgba(254, 240, 138, 0.35)', 0.55);

        if (seasonIdx === 3 && !epInfo.crisis) {
          wCtx.fillStyle = 'rgba(56, 189, 248, 0.08)';
          wCtx.fillRect(0, 0, WORLD_W, WORLD_H);
        }
        if (snowFx.coldK > 0) {
          // Cold water: uniform mild desaturation + icy blue grade (fades in/out over ~4s)
          wCtx.save();
          wCtx.globalCompositeOperation = 'saturation';
          wCtx.globalAlpha = 0.32 * snowFx.coldK;
          wCtx.fillStyle = '#808080';
          wCtx.fillRect(0, 0, WORLD_W, WORLD_H);
          wCtx.globalCompositeOperation = 'multiply';
          wCtx.globalAlpha = 0.5 * snowFx.coldK;
          wCtx.fillStyle = '#cfe2f3';
          wCtx.fillRect(0, 0, WORLD_W, WORLD_H);
          wCtx.restore();
        }
        if (epochTransitionFlash > 0) {
          wCtx.fillStyle = `rgba(254, 249, 195, ${(epochTransitionFlash * 0.25).toFixed(3)})`;
          wCtx.fillRect(0, 0, WORLD_W, WORLD_H);
          epochTransitionFlash = Math.max(0, epochTransitionFlash - dt * 1.4);
        }

        // Blit 416 x 234 Pixel Canvas to Screen with Nearest-Neighbor Scaling!
        const vt = getViewTransform();
        ctx2d.imageSmoothingEnabled = false;
        ctx2d.fillStyle = '#143844';
        ctx2d.fillRect(0, 0, vt.cw, vt.ch);
        ctx2d.drawImage(
          worldCanvas,
          0, 0, WORLD_W, WORLD_H,
          vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale)
        );

        // Edge frost sits on the "lens" (screen space), so it stays put while zooming/panning
        if (snowFx.frostP > 0) {
          if (!snowFx.frostStages) snowFx.frostStages = buildFrostStages();
          const k = Math.min(5, Math.floor(snowFx.frostP * 6 - 1e-6));
          ctx2d.drawImage(snowFx.frostStages[Math.max(0, k)], 0, 0, WORLD_W, WORLD_H, 0, 0, vt.cw, vt.ch);
        }

        const reefEl = document.getElementById('badgeReef');
        if (reefEl) reefEl.textContent = epNum === 1 ? '矿物礁 +DNA' : '叠层石 +DNA';
        projectBadge('badgeVent',    72,  49,  true, vt);
        projectBadge('badgeMineral', 87,  111, !!state.unlockedRes.protein, vt);
        projectBadge('badgeReef',    280, 142, true, vt);
        projectBadge('badgeShore',   351, 55,  !!state.unlockedRes.biomass, vt);
        projectBadge('badgePhage',   predator.x, predator.y - 23, predator.active, vt);

        if (cvMode === 'enter' || cvMode === 'exit') {
          hideWorldBadges();
          blitCellTransition(vt, t, dt || 0);
          if (cellView.prog >= 1) finishCellTransition();
        }
      }

      function updateViewportEntities(dt) {
        if (!vesicle.active) {
          vesicle.cooldown -= dt;
          if (vesicle.cooldown <= 0) {
            vesicle.active = true;
            vesicle.x = 150 + Math.random() * 88;
            vesicle.y = 108 + Math.random() * 46;
            vesicle.vx = (Math.random() < 0.5 ? 1 : -1) * (5.0 + Math.random() * 3.5);
            vesicle.vy = (Math.random() - 0.5) * 3.2;
          }
        } else {
          vesicle.x += vesicle.vx * dt;
          vesicle.y += vesicle.vy * dt;
          if (vesicle.x < 138 || vesicle.x > 250) vesicle.vx *= -1;
          if (vesicle.y < 100 || vesicle.y > 162) vesicle.vy *= -1;
        }

        const hasDna = state.unlockedRes.dna && (state.structures.organelle >= 2 || state.techs.nucleic_replication);
        if (!hasDna) return;

        if (!predator.active) {
          predator.cooldown -= dt;
          if (predator.cooldown <= 0) {
            predator.active = true;
            predator.maxHp = state.techs.eukaryote ? 4 : 3;
            predator.hp = predator.maxHp;
            const ang = Math.random() * Math.PI * 2;
            predator.x = 195 + Math.cos(ang) * 62;
            predator.y = 131 + Math.sin(ang) * 34;
            predator.autoTimer = 0;
            addLog('红晶噬菌体侵入浅海！点击病毒击退，或升级「溶酶体」自动消灭。', 'crisis');
          }
        } else {
          const hp = getHeroWorldPos();
          const dx = hp.x - predator.x;
          const dy = hp.y - predator.y;
          const dist = Math.hypot(dx, dy);
          if (dist > 32) {
            predator.x += (dx / dist) * 7.5 * dt;
            predator.y += (dy / dist) * 6.0 * dt;
          }
          const lyso = state.structures.lysosome || 0;
          if (lyso > 0) {
            predator.autoTimer += dt * (0.48 + lyso * 0.35);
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
        let m = 1 + (state.structures.flagellum || 0) * 0.2;
        if (hasMut('phagocytosis')) m *= 1.45;
        if (getActiveGenusDef().id === 'carnivora') m *= 1.22;
        return m;
      }

      function hitTestPixelWorld(wx, wy) {
        if (predator.active && Math.hypot(wx - predator.x, wy - predator.y) < 22) return 'phage';
        if (vesicle.active && Math.hypot(wx - vesicle.x, wy - vesicle.y) < 14) return 'vesicle';
        if (state.unlockedRes.protein && Math.hypot(wx - 87, wy - 137) < 24) return 'protein';
        const hp = getHeroWorldPos();
        if (Math.hypot(wx - hp.x, wy - hp.y) < 28) return 'cell';
        if (Math.hypot(wx - 72, wy - 88) < 46 || Math.hypot(wx - 121, wy - 170) < 20) return 'rna_vent';
        if (Math.hypot(wx - 283, wy - 165) < 33 || Math.hypot(wx - 302, wy - 89) < 28) return 'dna';
        if (state.unlockedRes.biomass && wx > 315 && wy < 152) return 'biomass';
        return null;
      }

      function clickRna(clientX, clientY, wx = 195, wy = 131) {
        cellRecoil = 1;
        const base = state.techs.lipid_vesicle ? 2 : 1;
        const gain = base * getClickBonusMult();
        const added = addResource('rna', gain);
        AudioFX.tap(480 + Math.random() * 60, 0.05, 'triangle', 0.035);
        spawnPixelBurst(wx, wy, '#2dd4bf', 9);
        spawnFloat(added > 0 ? `+${fmt(added)} RNA` : 'RNA 已满', added > 0 ? '#0f766e' : '#b45309', clientX, clientY);
        refreshFastUI();
      }

      function clickDna(clientX, clientY, wx = 283, wy = 162) {
        const rnaNeed = state.techs.nucleic_replication ? 1.2 : 2;
        const dnaGain = (state.techs.nucleic_replication ? 1.5 : 1) * getClickBonusMult();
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
        spawnPixelBurst(87, 137, '#fb923c', 10);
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
        spawnPixelBurst(348, 118, '#84cc16', 10);
        spawnFloat(`+${fmt(added)} 生物质`, '#3f6212', clientX, clientY);
        refreshFastUI();
      }

      function hitPredator(clientX, clientY, isAuto = false) {
        if (!predator.active) return;
        predator.hp -= 1;
        predator.hitFlash = 1;
        spawnPixelBurst(predator.x, predator.y, '#e11d48', 8);

        if (predator.hp > 0) {
          AudioFX.tap(320, 0.05, 'square', 0.03);
          if (!isAuto) spawnFloat(`击中病毒 (${predator.hp}/${predator.maxHp})`, '#be123c', clientX, clientY);
          return;
        }

        predator.active = false;
        predator.cooldown = 34 + Math.random() * 18;
        spawnPixelBurst(predator.x, predator.y, '#fbbf24', 14);

        const caps = getCaps();
        const lysoBonus = 1 + (state.structures.lysosome || 0) * 0.25;
        const phagoBonus = (hasMut('phagocytosis') ? 2.0 : 1.0) * (getActiveGenusDef().id === 'carnivora' ? 1.22 : 1.0);
        const rLoot = Math.max(14, Math.round(caps.rna * 0.12 * lysoBonus * phagoBonus));
        const dLoot = Math.max(8, Math.round(caps.dna * 0.14 * lysoBonus * phagoBonus));
        addResource('rna', rLoot);
        addResource('dna', dLoot);

        AudioFX.chord();
        spawnFloat(`${isAuto ? '自动杀毒' : '消灭病毒'} +${dLoot} DNA!`, '#be123c', clientX, clientY);
        addLog(`${isAuto ? '溶酶体自动消灭' : '手动消灭'}来袭病毒，抢回 +${rLoot} RNA、+${dLoot} DNA！`, 'crisis');
        refreshFastUI();
      }

      function handlePixelCanvasClick(e) {
        if (dragMoved) return;
        if (cellView.mode === 'enter' || cellView.mode === 'exit') return;
        if (cellView.mode === 'cell') { handleCellViewClick(e); return; }
        const { wx, wy } = screenClientToWorld(e.clientX, e.clientY);
        const hit = hitTestPixelWorld(wx, wy);
        if (hit === 'phage') { hitPredator(e.clientX, e.clientY, false); return; }
        if (hit === 'vesicle') {
          vesicle.active = false;
          vesicle.cooldown = 20 + Math.random() * 14;
          const caps = getCaps();
          const phago = hasMut('phagocytosis') ? 2.0 : 1.0;
          const rGain = Math.max(14, Math.floor(caps.rna * 0.16 * phago));
          const dGain = Math.max(6, Math.floor(caps.dna * 0.14 * phago));
          addResource('rna', rGain);
          addResource('dna', dGain);
          state.activeBuff = { name: '加速 ×1.4', mult: 1.4, remainingSec: 18 };
          AudioFX.chord();
          spawnPixelBurst(wx, wy, '#fbbf24', 12);
          spawnFloat(`+${rGain} RNA · +${dGain} DNA`, '#b45309', e.clientX, e.clientY);
          addLog(`捡到金色营养泡：+${rGain} RNA、+${dGain} DNA，18 秒内产出 ×1.4！`, 'info');
          refreshFastUI();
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
      let quickTechSignature = '';

      function triggerCrisisIfReady() {
        if (state.activeCrisis) return;
        if (state.techs.eukaryote && !state.resolvedCrises.oxidation) {
          state.activeCrisis = 'oxidation';
          state.ageMa = Math.min(state.ageMa, 2420.0);
          AudioFX.alert();
          addLog('⚠ 氧气危机：海里氧气过多导致中毒！先研究「有氧呼吸」再点顶部红条解除。', 'crisis');
          showToast('⚠ 氧气危机爆发！');
        } else if (state.techs.multicellular && state.resolvedCrises.oxidation && !state.resolvedCrises.snowball) {
          state.activeCrisis = 'snowball';
          state.ageMa = Math.min(state.ageMa, 720.0);
          AudioFX.alert();
          addLog('⚠ 全球冰封：海面结冰减产！攒够 ATP 和生物质点顶部红条抗寒过关。', 'crisis');
          addLog('头顶的海冰往下渗出又冷又咸的卤水，冻成一根根冰柱，正慢慢长向海底。', 'crisis');
          showToast('⚠ 全球冰封降临！');
        }
      }

      function resolveActiveCrisis() {
        if (!state.activeCrisis) return;
        const c = CRISES[state.activeCrisis];
        if (!c || !c.canResolve(state) || !canAfford(c.resolveCost)) return;
        payCost(c.resolveCost);
        state.resolvedCrises[c.id] = true;
        state.activeCrisis = null;
        AudioFX.chord();
        spawnPixelBurst(0, 0.5, '#34d399', 18);
        addLog(`★ 跨越演化大过滤器：${c.rewardLog}`, 'milestone');
        showToast('大灭绝危机成功化解，获得永久演化增益！');
        triggerCrisisIfReady(); // Immediately check if next crisis is queued!
        renderAllPanels(true);
      }

      function chooseMutation(tierId, optId) {
        const tier = MUTATION_TIERS.find(t => t.id === tierId);
        if (!tier || state.mutations[tierId] || !tier.unlockReq(state)) return;
        if (!canAfford(tier.cost)) return;
        const opt = tier.options.find(o => o.id === optId);
        if (!opt) return;

        payCost(tier.cost);
        state.mutations[tierId] = optId;
        renderSpeciesPanel();
        AudioFX.chord();
        spawnPixelBurst(0, 0.5, '#f59e0b', 16);
        addLog(`基因突变定型：【${opt.name}】—— ${opt.effect}。`, 'milestone');
        showToast(`已演化突变：${opt.name}`);
        renderAllPanels(true);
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
        const def = STRUCTURES.find(s => s.id === structId);
        if (!def) return;
        if (forceQueue || state.queueMode || holdQKey) {
          enqueueItem('struct', def.id, def.name);
          return;
        }
        const bulk = getBulkInfo(def);
        if (!bulk.affordable) return;
        payCost(bulk.cost);
        const prev = state.structures[structId] || 0;
        state.structures[structId] = prev + bulk.count;
        cellRecoil = 1;
        spawnPixelBurst(0, 0.5, '#0d9488', 10);
        AudioFX.tap(390 + state.structures[structId] * 16, 0.07, 'triangle', 0.045);

        if (prev === 0) {
          addLog(`首次演化出「${def.name}」：${def.desc}`, 'milestone');
        }
        renderAllPanels(true);
      }

      function handleTechAction(techId, forceQueue = false) {
        const tech = TECHS.find(t => t.id === techId);
        if (!tech || state.techs[techId]) return;
        if (forceQueue || state.queueMode || holdQKey) {
          enqueueItem('tech', tech.id, `突破: ${tech.name}`);
          return;
        }
        if (!isTechAvailable(tech) || !canAfford(tech.cost)) return;
        payCost(tech.cost);
        state.techs[tech.id] = true;

        if (tech.id === 'rna_translation') state.unlockedRes.protein = true;
        if (tech.id === 'aerobic_respiration') state.unlockedRes.atp = true;
        if (tech.id === 'multicellular') state.unlockedRes.biomass = true;
        if (tech.id === 'sentience') {
          addLog('大脑皮层与因果逻辑觉醒！现在可在「种族图谱」页签正式确立你的智慧物种并导出石器时代种子。', 'milestone');
        }

        const nextT = TECHS.find(x => isTechAvailable(x));
        if (nextT) state.selectedTechId = nextT.id;

        AudioFX.chord();
        spawnPixelBurst(0, 0.5, '#fbbf24', 18);
        addLog(`阶段突破【${tech.name}】：${tech.desc}`, 'milestone');
        showToast(`演化突破：${tech.name}`);

        triggerCrisisIfReady();
        renderAllPanels(true);
      }

      function processQueue() {
        if (!state.queue.length) return;
        const head = state.queue[0];
        if (head.kind === 'struct') {
          const def = STRUCTURES.find(s => s.id === head.id);
          if (!def || !def.unlocked(state)) return;
          const stepCost = getStructureSingleCost(def, 0);
          if (canAfford(stepCost)) {
            payCost(stepCost);
            state.structures[def.id] = (state.structures[def.id] || 0) + 1;
            state.queue.shift();
            AudioFX.tap(460, 0.05, 'triangle', 0.035);
            addLog(`队列自动完成：「${def.name}」升至 Lv.${state.structures[def.id]}`, 'info');
            renderAllPanels(true);
          }
        } else if (head.kind === 'tech') {
          const tech = TECHS.find(t => t.id === head.id);
          if (!tech || state.techs[tech.id]) {
            state.queue.shift();
            renderQueue();
            return;
          }
          if (isTechAvailable(tech) && canAfford(tech.cost)) {
            state.queue.shift();
            handleTechAction(tech.id, false);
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

        for (const r of Object.values(RESOURCES)) {
          let row = document.getElementById(`res-row-${r.id}`);
          if (!state.unlockedRes[r.id]) {
            if (row) row.classList.add('hidden');
            continue;
          }
          if (!row) {
            row = document.createElement('div');
            row.id = `res-row-${r.id}`;
            row.setAttribute('data-hover-res', r.id);
            row.className = 'rounded-md bg-white/94 border border-stone-300 px-2.5 py-1.5 shadow-2xs transition';
            row.innerHTML = `
              <div class="flex items-center justify-between text-xs">
                <span class="font-bold" style="color:${r.color}">${r.name} <span class="text-[10px] font-normal text-stone-500">${r.sub}</span></span>
                <div class="flex items-center gap-1.5">
                  <svg width="42" height="12" class="inline-block opacity-75"><polyline id="res-spark-${r.id}" fill="none" stroke="${r.stroke}" stroke-width="1.3" points="" /></svg>
                  <span id="res-rate-${r.id}" class="mono text-[11px] font-semibold text-stone-400">+0/s</span>
                </div>
              </div>
              <div class="flex items-center justify-between text-[11px] mono text-stone-700 mt-0.5">
                <span id="res-val-${r.id}">0 / 0</span>
                <span id="res-pct-${r.id}" class="text-[10px] text-stone-400">0%</span>
              </div>
              <div class="w-full h-1.5 bg-stone-200/90 rounded-full overflow-hidden mt-1">
                <div id="res-bar-${r.id}" class="h-full ${r.bar} transition-all duration-150" style="width:0%"></div>
              </div>
            `;
            container.appendChild(row);
          }
          row.classList.remove('hidden');

          const val = state.resources[r.id] || 0;
          const cap = caps[r.id];
          const pct = Math.min(100, (val / Math.max(1, cap)) * 100);
          const rate = rates[r.id] || 0;
          const near = pct >= 96;

          row.classList.toggle('cap-near', near);
          const rateEl = document.getElementById(`res-rate-${r.id}`);
          rateEl.textContent = `+${fmt(rate)}/s`;
          rateEl.className = `mono text-[11px] font-semibold ${rate > 0 ? 'text-teal-800' : 'text-stone-400'}`;

          document.getElementById(`res-val-${r.id}`).innerHTML = `${fmt(val)} <span class="text-stone-400">/ ${fmt(cap)}</span>`;
          const pctEl = document.getElementById(`res-pct-${r.id}`);
          pctEl.textContent = `${Math.floor(pct)}%`;
          pctEl.className = `text-[10px] ${near ? 'text-amber-700 font-bold' : 'text-stone-400'}`;
          document.getElementById(`res-bar-${r.id}`).style.width = `${pct.toFixed(1)}%`;
          document.getElementById(`res-spark-${r.id}`).setAttribute('points', buildSparklinePoints(r.id));
        }

        const drainBadge = document.getElementById('parasiteDrainBadge');
        drainBadge.classList.toggle('hidden', !predator.active);
        if (predator.active) {
          drainBadge.textContent = hasMut('silicate_wall') ? '病毒 -9%' : '病毒 -18%';
        }

        const cMult = getClickBonusMult();
        const rnaClick = (state.techs.lipid_vesicle ? 2 : 1) * cMult;
        document.getElementById('rnaClickHint').textContent = `+${fmt(rnaClick)} / 次`;

        const rnaNeed = state.techs.nucleic_replication ? 1.2 : 2;
        const dnaClick = (state.techs.nucleic_replication ? 1.5 : 1) * cMult;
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
        const c = CRISES[state.activeCrisis];
        banner.classList.remove('hidden');
        headerBadge.classList.remove('hidden');
        headerBadge.classList.add('inline-flex');

        document.getElementById('crisisTitle').textContent = c.title;
        document.getElementById('crisisPenaltyTag').textContent = c.penaltyDesc;
        document.getElementById('crisisDesc').textContent = c.desc;

        const btn = document.getElementById('btnResolveCrisis');
        const ready = c.canResolve(state) && canAfford(c.resolveCost);
        btn.disabled = !ready;
        btn.textContent = ready ? '立即适应' : '资源不足';
      }

      // PERSISTENT-DOM Evolve Grid: Only rebuilds skeleton when unlocked set changes, patches numbers in-place every frame!
      function renderEvolveGrid(forceRebuild = false) {
        const sGrid = document.getElementById('gridStructures');
        const unlockedList = STRUCTURES.filter(d => d.unlocked(state));
        const lockedList = STRUCTURES.filter(d => !d.unlocked(state)).slice(0, 2);

        document.getElementById('structCountBadge').textContent = `(${unlockedList.length}/${STRUCTURES.length})`;

        const newStructSig = unlockedList.map(d => d.id).join(',') + '|' + lockedList.map(d => d.id).join(',');
        if (forceRebuild || newStructSig !== structGridSignature) {
          structGridSignature = newStructSig;
          let html = unlockedList.map(def => `
            <button id="card-struct-${def.id}" data-struct="${def.id}" class="evolve-btn p-2.5 text-left flex flex-col justify-between min-h-[82px]">
              <div class="flex items-start justify-between gap-1 pointer-events-none">
                <div>
                  <span class="text-xs font-bold text-stone-900">${def.name}</span>
                  <span class="ml-1 text-[10px] px-1.5 py-0.2 rounded bg-stone-200/90 text-stone-700 font-medium">${def.tag}</span>
                </div>
                <span id="struct-cnt-${def.id}" class="mono text-xs font-bold px-1.5 py-0.2 rounded bg-teal-50 border border-teal-200/80 text-teal-900">0</span>
              </div>
              <div class="text-[11px] text-teal-900 font-medium mt-1 pointer-events-none">${def.effectDesc}</div>
              <div class="text-[10px] mono mt-1.5 flex items-end justify-between gap-1.5 pointer-events-none">
                <span id="struct-cost-${def.id}" class="leading-snug"></span>
                <span id="struct-pct-${def.id}" class="text-stone-400 shrink-0">0%</span>
              </div>
              <div id="struct-fill-${def.id}" class="evolve-btn-fill" style="width:0%"></div>
            </button>
          `).join('');

          html += lockedList.map(def => `
            <div class="evolve-ghost-card p-2.5 flex flex-col justify-between min-h-[82px] select-none">
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold text-stone-600">🔒 ${def.name}</span>
                <span class="text-[10px] px-1.5 rounded bg-stone-200/70 text-stone-500">待演化</span>
              </div>
              <div class="text-[10px] text-stone-500 mt-1">${def.effectDesc}</div>
              <div class="text-[10px] text-amber-800/85 font-medium mt-1">${def.unlockHint}</div>
            </div>
          `).join('');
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

        // Persistent Quick Milestones Grid
        const availTechs = TECHS.filter(t => isTechAvailable(t));
        const qSec = document.getElementById('quickTechSection');
        const qGrid = document.getElementById('gridQuickTechs');
        if (!availTechs.length) {
          qSec.classList.add('hidden');
          quickTechSignature = '';
        } else {
          qSec.classList.remove('hidden');
          const newTechSig = availTechs.map(t => t.id).join(',');
          if (forceRebuild || newTechSig !== quickTechSignature) {
            quickTechSignature = newTechSig;
            qGrid.innerHTML = availTechs.map(t => `
              <button id="card-qtech-${t.id}" data-quicktech="${t.id}" class="evolve-btn p-2.5 text-left flex flex-col justify-between min-h-[80px]">
                <div class="flex items-center justify-between gap-1 pointer-events-none">
                  <span class="text-xs font-bold text-amber-950">★ ${t.name}</span>
                  <span class="text-[10px] px-1.5 py-0.2 rounded bg-amber-200/90 text-amber-950 font-semibold shrink-0">里程碑</span>
                </div>
                <div class="text-[10px] text-stone-700 line-clamp-2 mt-0.5 leading-snug pointer-events-none">${t.desc}</div>
                <div class="text-[10px] mono mt-1 flex items-end justify-between gap-1 pointer-events-none">
                  <span id="qtech-cost-${t.id}" class="leading-snug"></span>
                  <span id="qtech-pct-${t.id}" class="text-amber-800 font-semibold shrink-0">0%</span>
                </div>
                <div id="qtech-fill-${t.id}" class="evolve-btn-fill" style="width:0%"></div>
              </button>
            `).join('');
          }

          for (const t of availTechs) {
            const btn = document.getElementById(`card-qtech-${t.id}`);
            if (!btn) continue;
            const ok = canAfford(t.cost);
            const pct = getCostProgressPct(t.cost);
            btn.classList.toggle('is-tech-ready', ok);
            btn.classList.toggle('is-disabled', !ok);
            document.getElementById(`qtech-cost-${t.id}`).innerHTML = formatInlineCost(t.cost);
            document.getElementById(`qtech-pct-${t.id}`).textContent = `${Math.floor(pct)}%`;
            document.getElementById(`qtech-fill-${t.id}`).style.width = `${pct.toFixed(0)}%`;
          }
        }
      }

      function renderMutationsPanel(onlyBadges = false) {
        const chosenCount = Object.values(state.mutations).filter(Boolean).length;
        let readyTiers = 0;
        for (const t of MUTATION_TIERS) {
          if (!state.mutations[t.id] && t.unlockReq(state) && canAfford(t.cost)) readyTiers++;
        }

        const badge = document.getElementById('mutBadge');
        badge.textContent = readyTiers > 0 ? '可突变!' : `${chosenCount}/3`;
        badge.className = readyTiers > 0
          ? 'ml-1 px-1.5 py-0.2 rounded-full bg-amber-600 text-white text-[10px] mono font-bold'
          : 'ml-1 px-1.5 py-0.2 rounded-full bg-stone-200 text-stone-700 text-[10px] mono';

        document.getElementById('mutHeaderProgress').textContent = `${chosenCount} / 3`;
        if (onlyBadges) return;

        const box = document.getElementById('mutationTiersList');
        box.innerHTML = MUTATION_TIERS.map(tier => {
          const unlocked = tier.unlockReq(state);
          const picked = state.mutations[tier.id];
          const affordable = unlocked && !picked && canAfford(tier.cost);

          if (!unlocked) {
            return `
              <div class="evolve-ghost-card p-3 flex items-center justify-between">
                <div>
                  <div class="text-xs font-bold text-stone-600">🔒 ${tier.title}</div>
                  <div class="text-[11px] text-stone-500 mt-0.5">${tier.unlockHint}</div>
                </div>
                <span class="text-[10px] mono px-2 py-0.5 rounded bg-stone-200 text-stone-500">未解锁</span>
              </div>
            `;
          }

          return `
            <div class="rounded-lg bg-white border border-stone-300 px-2.5 py-1.5 shadow-2xs">
              <div class="flex flex-wrap items-center justify-between gap-1 mb-1">
                <span class="text-[11px] font-bold text-stone-900">${tier.title}</span>
                <span class="text-[10.5px] mono">${picked ? '<span class="text-teal-800 font-bold">✓ 已定型</span>' : `消耗：${formatInlineCost(tier.cost)}`}</span>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                ${tier.options.map(opt => {
                  const isChosen = picked === opt.id;
                  const isLockedOut = picked && !isChosen;
                  return `
                    <button data-mut-tier="${tier.id}" data-mut-opt="${opt.id}" class="text-left px-2.5 py-1.5 rounded border transition ${
                      isChosen
                        ? 'bg-teal-50/90 border-teal-600 ring-1 ring-teal-500/40'
                        : (isLockedOut ? 'bg-stone-100 border-stone-200 opacity-50 cursor-not-allowed' : (affordable ? 'bg-amber-50/50 border-amber-400 hover:border-teal-600 cursor-pointer' : 'bg-stone-50 border-stone-200 opacity-75 cursor-not-allowed'))
                    }" ${(picked || !affordable) ? 'disabled' : ''}>
                      <div class="flex items-center justify-between pointer-events-none">
                        <span class="text-xs font-bold text-stone-900">${opt.name}</span>
                        <span class="text-[10px] font-bold ${isChosen ? 'text-teal-800' : 'text-amber-800'}">${isChosen ? '✓ 已激活' : (isLockedOut ? '互斥' : '选择')}</span>
                      </div>
                      <div class="text-[10.5px] font-semibold text-teal-800 mt-0.5 leading-tight pointer-events-none">${opt.effect}</div>
                      <div class="text-[10px] text-stone-500 mt-0.5 leading-tight pointer-events-none">${opt.desc}</div>
                    </button>
                  `;
                }).join('')}
              </div>
            </div>
          `;
        }).join('');
      }

      function renderGenePanel(onlyBadge = false) {
        const unlocked = !!state.techs.rna_translation;
        const badge = document.getElementById('freeGeneBadge');

        if (!unlocked) {
          badge.textContent = '待解锁';
          badge.className = 'ml-1 px-1.5 py-0.2 rounded-full bg-stone-200 text-stone-500 text-[10px] mono';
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
          ? 'ml-1 px-1.5 py-0.2 rounded-full bg-teal-700 text-amber-50 text-[10px] mono font-bold'
          : 'ml-1 px-1.5 py-0.2 rounded-full bg-stone-200 text-stone-700 text-[10px] mono';

        if (onlyBadge) return;

        document.getElementById('dnaLockedBanner').classList.add('hidden');
        document.getElementById('dnaActiveContent').classList.remove('hidden');
        document.getElementById('genePointsAvail').textContent = avail;
        document.getElementById('genePointsTotal').textContent = total;

        const list = document.getElementById('geneChannelsList');
        list.innerHTML = GENE_CHANNELS.map(ch => {
          const pts = state.geneAlloc[ch.id] || 0;
          return `
            <div class="rounded-lg bg-white border border-stone-300 p-3 flex flex-col justify-between gap-2.5 shadow-2xs">
              <div>
                <div class="flex items-center justify-between">
                  <span class="text-xs font-bold ${ch.color}">${ch.name}</span>
                  <span class="mono text-xs font-bold px-2 py-0.5 rounded border ${ch.badgeBg}">${pts} 点</span>
                </div>
                <p class="text-[11px] text-stone-600 mt-1.5 leading-snug">${ch.desc}</p>
              </div>
              <div class="flex items-center gap-1.5">
                <button data-gene-dec="${ch.id}" class="flex-1 py-1 rounded border border-stone-300 bg-stone-100 hover:bg-stone-200 text-xs font-bold text-stone-700 disabled:opacity-40" ${pts <= 0 ? 'disabled' : ''}>- 减少</button>
                <button data-gene-inc="${ch.id}" class="flex-1 py-1 rounded border border-teal-700 bg-teal-700 hover:bg-teal-800 text-xs font-bold text-white disabled:opacity-40" ${avail <= 0 ? 'disabled' : ''}>+ 增加</button>
              </div>
            </div>
          `;
        }).join('');
      }

      function renderTechTree(onlyBadge = false) {
        let readyCount = 0;
        for (const t of TECHS) {
          if (isTechAvailable(t) && canAfford(t.cost)) readyCount++;
        }
        const badge = document.getElementById('techBadge');
        badge.classList.toggle('hidden', readyCount === 0);
        if (readyCount > 0) badge.textContent = readyCount;
        if (onlyBadge) return;

        const svg = document.getElementById('techTreeSvg');
        let edges = '';
        let nodes = '';

        for (const t of TECHS) {
          for (const pId of t.prereqs) {
            const p = TECHS.find(x => x.id === pId);
            if (!p) continue;
            const both = state.techs[p.id] && state.techs[t.id];
            const active = state.techs[p.id] && !state.techs[t.id];
            const stroke = both ? '#0f766e' : (active ? '#d97706' : '#d6cbb8');
            edges += `<line x1="${p.x}" y1="${p.y}" x2="${t.x}" y2="${t.y}" stroke="${stroke}" stroke-width="${both ? 2.5 : 1.7}" class="${active ? 'flow-line' : ''}" />`;
          }
        }

        for (const t of TECHS) {
          const done = !!state.techs[t.id];
          const avail = isTechAvailable(t);
          const ok = avail && canAfford(t.cost);
          const sel = state.selectedTechId === t.id;

          let fill = '#efe9dc', stroke = '#cbbda4', txt = '#8c7d68';
          if (done) { fill = '#ccfbf1'; stroke = '#0f766e'; txt = '#115e59'; }
          else if (ok) { fill = '#fef3c7'; stroke = '#d97706'; txt = '#92400e'; }
          else if (avail) { fill = '#ffffff'; stroke = '#78716c'; txt = '#292524'; }

          const leftSide = done ? '#0f766e' : (ok ? '#b45309' : '#a89982');
          const rightSide = done ? '#14b8a6' : (ok ? '#d97706' : '#c4b59d');
          const iconMap = {
            lipid_vesicle: `<circle cx="${t.x}" cy="${t.y}" r="6.2" fill="none" stroke="${txt}" stroke-width="1.5"/><circle cx="${t.x}" cy="${t.y}" r="2.3" fill="${txt}"/>`,
            rna_translation: `<path d="M${t.x-6},${t.y-2} Q${t.x-3},${t.y-6} ${t.x},${t.y} T${t.x+6},${t.y+2}" fill="none" stroke="${txt}" stroke-width="1.6"/><circle cx="${t.x-3}" cy="${t.y+3}" r="1.8" fill="${txt}"/><circle cx="${t.x+3}" cy="${t.y-3}" r="1.8" fill="${txt}"/>`,
            nucleic_replication: `<path d="M${t.x-6},${t.y-4} C${t.x-1},${t.y-4} ${t.x+1},${t.y+4} ${t.x+6},${t.y+4} M${t.x-6},${t.y+4} C${t.x-1},${t.y+4} ${t.x+1},${t.y-4} ${t.x+6},${t.y-4}" fill="none" stroke="${txt}" stroke-width="1.5"/>`,
            innate_immunity: `<polygon points="${t.x},${t.y-6.5} ${t.x+5.5},${t.y-3} ${t.x+4},${t.y+4.5} ${t.x},${t.y+6.8} ${t.x-4},${t.y+4.5} ${t.x-5.5},${t.y-3}" fill="none" stroke="${txt}" stroke-width="1.5"/>`,
            motility: `<path d="M${t.x+5},${t.y} a3.2,2.4 0 1,0 -6.4,0 a3.2,2.4 0 1,0 6.4,0 M${t.x-1.5},${t.y} Q${t.x-4.5},${t.y-4} ${t.x-7.5},${t.y+2}" fill="none" stroke="${txt}" stroke-width="1.5"/>`,
            eukaryote: `<ellipse cx="${t.x}" cy="${t.y}" rx="7" ry="5" fill="none" stroke="${txt}" stroke-width="1.5"/><circle cx="${t.x-1.5}" cy="${t.y}" r="2.2" fill="${txt}"/><circle cx="${t.x+3}" cy="${t.y+1}" r="1.3" fill="${txt}"/>`,
            aerobic_respiration: `<polygon points="${t.x+1},${t.y-6.5} ${t.x-4.5},${t.y+0.5} ${t.x-0.5},${t.y+0.5} ${t.x-1.5},${t.y+6.5} ${t.x+4.5},${t.y-0.8} ${t.x+0.5},${t.y-0.8}" fill="${txt}"/>`,
            multicellular: `<circle cx="${t.x}" cy="${t.y-3.2}" r="2.7" fill="none" stroke="${txt}" stroke-width="1.4"/><circle cx="${t.x-3.2}" cy="${t.y+2.2}" r="2.7" fill="none" stroke="${txt}" stroke-width="1.4"/><circle cx="${t.x+3.2}" cy="${t.y+2.2}" r="2.7" fill="none" stroke="${txt}" stroke-width="1.4"/>`,
            nervous_system: `<circle cx="${t.x}" cy="${t.y}" r="2.6" fill="${txt}"/><line x1="${t.x}" y1="${t.y}" x2="${t.x-6}" y2="${t.y-4}" stroke="${txt}" stroke-width="1.3"/><line x1="${t.x}" y1="${t.y}" x2="${t.x+6}" y2="${t.y-4}" stroke="${txt}" stroke-width="1.3"/><line x1="${t.x}" y1="${t.y}" x2="${t.x}" y2="${t.y+6}" stroke="${txt}" stroke-width="1.3"/>`,
            sentience: `<path d="M${t.x},${t.y-7} C${t.x+4.5},${t.y-2.5} ${t.x+5},${t.y+3} ${t.x},${t.y+6.2} C${t.x-5},${t.y+3} ${t.x-4.5},${t.y-2.5} ${t.x},${t.y-7} Z" fill="${txt}" opacity="0.88"/>`
          };
          nodes += `
            <g data-tech="${t.id}" class="svg-interactive">
              ${sel ? `<polygon points="${t.x},${t.y - 23} ${t.x + 31},${t.y} ${t.x},${t.y + 25} ${t.x - 31},${t.y}" fill="none" stroke="#0f766e" stroke-width="1.8" stroke-dasharray="4 3" />` : ''}
              <!-- 2.5D Dual-Shaded Isometric Pedestal -->
              <polygon points="${t.x - 24},${t.y} ${t.x},${t.y + 15.5} ${t.x},${t.y + 23} ${t.x - 24},${t.y + 7.5}" fill="${leftSide}" />
              <polygon points="${t.x},${t.y + 15.5} ${t.x + 24},${t.y} ${t.x + 24},${t.y + 7.5} ${t.x},${t.y + 23}" fill="${rightSide}" />
              <polygon points="${t.x},${t.y - 15.5} ${t.x + 24},${t.y} ${t.x},${t.y + 15.5} ${t.x - 24},${t.y}" fill="${fill}" stroke="${stroke}" stroke-width="1.7" />
              <polygon points="${t.x},${t.y - 12} ${t.x + 18.5},${t.y} ${t.x},${t.y + 12} ${t.x - 18.5},${t.y}" fill="none" stroke="${stroke}" stroke-opacity="0.35" stroke-width="1" />
              ${iconMap[t.id] || ''}
              ${done ? `<circle cx="${t.x + 15}" cy="${t.y - 8}" r="5.2" fill="#0f766e"/><text x="${t.x + 15}" y="${t.y - 5.2}" text-anchor="middle" fill="#fffbeb" font-size="7.5" font-weight="900">✓</text>` : ''}
              <text x="${t.x}" y="${t.y + 35}" text-anchor="middle" fill="${txt}" font-size="10" font-weight="700">${t.name}</text>
            </g>
          `;
        }
        svg.innerHTML = edges + nodes;

        const sel = TECHS.find(t => t.id === state.selectedTechId) || TECHS[0];
        if (sel) {
          const done = !!state.techs[sel.id];
          const avail = isTechAvailable(sel);
          const ok = avail && canAfford(sel.cost);
          document.getElementById('inspTitle').textContent = sel.name + (done ? '（已完成）' : '');
          document.getElementById('inspDesc').textContent = sel.desc;
          document.getElementById('inspCost').innerHTML = done
            ? '<span class="text-teal-800 font-semibold">✓ 已研究</span>'
            : `消耗：${formatInlineCost(sel.cost)}` + (!avail ? ' · <span class="text-amber-700">需先点前置项</span>' : '');
          const btn = document.getElementById('btnResearchSelected');
          btn.disabled = !ok;
          btn.textContent = done ? '已完成' : (ok ? '立即研究' : '未满足');
        }
      }

      function computePredictedSpecies() {
        const sp = SPECIES_CATALOG.find(s => s.id === (state.selectedSpeciesId || 'homo_sapiens')) || SPECIES_CATALOG[0];
        const genus = GENERA.find(g => g.id === sp.genusId) || GENERA[0];
        const hab = HABITAT_OPTIONS.find(h => h.id === (state.selectedHabitatId || 'valley')) || HABITAT_OPTIONS[0];
        const aff = computeSpeciesAffinity(sp);
        return {
          speciesId: sp.id,
          genusId: genus.id,
          genusName: genus.name,
          clade: sp.clade,
          habitatId: hab.id,
          affinityBonusPct: aff.bonusPct,
          name: `${sp.name} · ${hab.name}`,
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
        const curSpId = state.selectedSpeciesId || 'homo_sapiens';
        const selSp = SPECIES_CATALOG.find(s => s.id === curSpId) || SPECIES_CATALOG[0];
        const selGenus = GENERA.find(g => g.id === selSp.genusId) || GENERA[0];
        const selAff = computeSpeciesAffinity(selSp);

        // 1. Render Genus Filter Bar
        const filterBar = document.getElementById('genusFilterBar');
        if (filterBar) {
          const tabs = [{ id: 'all', label: '全部 (12)' }, ...GENERA.map(g => ({ id: g.id, label: g.name }))];
          filterBar.innerHTML = tabs.map(t => {
            const on = curFilter === t.id;
            return `<button data-genus-filter="${t.id}" class="px-2 py-0.5 rounded text-[11px] border transition ${
              on ? 'bg-teal-700 text-amber-50 border-teal-800 font-semibold shadow-2xs' : 'bg-white hover:bg-amber-50 text-stone-700 border-stone-300'
            }">${t.label}</button>`;
          }).join('');
        }

        // 2. Render 12 Species Cards Grid
        const grid = document.getElementById('speciesCardsGrid');
        if (grid) {
          const visibleSpecies = curFilter === 'all'
            ? SPECIES_CATALOG
            : SPECIES_CATALOG.filter(s => s.genusId === curFilter);
          grid.innerHTML = visibleSpecies.map(sp => {
            const g = GENERA.find(x => x.id === sp.genusId) || GENERA[0];
            const isSel = sp.id === curSpId;
            const aff = computeSpeciesAffinity(sp);
            return `
              <button data-select-species="${sp.id}" class="text-left rounded-lg px-2 py-1.5 border transition flex flex-col justify-between gap-1 ${
                isSel
                  ? 'bg-amber-50/95 border-teal-700 ring-1 ring-teal-600/45 shadow-xs'
                  : 'bg-white/95 hover:bg-amber-50/40 border-stone-300 hover:border-stone-400'
              }">
                <div class="w-full flex items-center gap-2 pointer-events-none">
                  <img src="${SPRITE_URIS[sp.id] || ''}" alt="${sp.name}" class="w-9 h-9 object-contain shrink-0 pixel-art-img rounded bg-amber-50/70 border border-stone-200/80 p-0.5" />
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center justify-between gap-1">
                      <span class="text-[11.5px] font-bold text-stone-900 truncate">${isSel ? '▸ ' : ''}${sp.name}</span>
                      <span class="text-[9px] px-1 py-0.1 rounded border font-semibold shrink-0 ${g.badgeCls}">${g.shortName}</span>
                    </div>
                    <div class="flex flex-wrap gap-1 mt-1">
                      ${sp.posTraits.map(pt => `<span class="text-[9px] px-1 py-0.1 rounded bg-emerald-50 text-emerald-900 border border-emerald-200">+${pt.name}</span>`).join('')}
                      <span class="text-[9px] px-1 py-0.1 rounded bg-rose-50 text-rose-900 border border-rose-200">-${sp.negTrait.name}</span>
                    </div>
                  </div>
                </div>
              </button>
            `;
          }).join('');
        }

        // 3. Render Selected Species Evolve-Style Positive/Negative Trait Breakdown + Founding Biome
        const box = document.getElementById('traitChoicesContainer');
        const mutNames = {
          fluid_membrane: '柔软薄皮', silicate_wall: '坚硬外壳',
          chemosynthesis: '吸收矿物', phagocytosis: '吞食猎物',
          bilateral: '流线鱼形', colonial: '抱团群居'
        };
        const affListHtml = selGenus.affinityMuts.map(m => {
          const hit = hasMut(m);
          return `<span class="px-1.5 py-0.2 rounded border text-[10px] ${hit ? 'bg-teal-50 border-teal-500 text-teal-900 font-bold' : 'bg-stone-100 border-stone-200 text-stone-500'}">${hit ? '✓ ' : ''}${mutNames[m] || m}</span>`;
        }).join(' ');

        box.innerHTML = `
          <div class="rounded-lg bg-white border border-stone-300 p-2.5 shadow-2xs space-y-1.5">
            <div class="flex items-center gap-2.5 border-b border-stone-200 pb-1.5">
              <img src="${SPRITE_URIS[selSp.id] || ''}" alt="${selSp.name}" class="w-12 h-12 object-contain shrink-0 pixel-art-img rounded-lg bg-teal-50/60 border border-teal-200 p-1" />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center justify-between gap-1">
                  <div>
                    <span class="text-xs font-bold text-stone-900">${selSp.name}</span>
                    <span class="text-[10px] text-stone-500 ml-1">${selGenus.name} · ${selSp.clade}</span>
                  </div>
                  <div class="flex flex-wrap items-center gap-1">
                    ${affListHtml}
                  </div>
                </div>
                <p class="text-[11px] text-stone-700 leading-snug mt-0.5">${selSp.lore}</p>
              </div>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[10.5px]">
              <div class="rounded p-1.5 bg-teal-50/70 border border-teal-200">
                <div class="font-bold text-teal-950">共性 · ${selGenus.sharedTrait.name}</div>
                <div class="text-stone-700 mt-0.5 leading-snug">${selGenus.sharedTrait.desc}</div>
              </div>
              ${selSp.posTraits.map(pt => `
                <div class="rounded p-1.5 bg-emerald-50/70 border border-emerald-200">
                  <div class="font-bold text-emerald-950">优点 · ${pt.name}</div>
                  <div class="text-stone-700 mt-0.5 leading-snug">${pt.desc}</div>
                </div>
              `).join('')}
              <div class="rounded p-1.5 bg-rose-50/70 border border-rose-200">
                <div class="font-bold text-rose-950">短板 · ${selSp.negTrait.name}</div>
                <div class="text-stone-700 mt-0.5 leading-snug">${selSp.negTrait.desc}</div>
              </div>
            </div>
          </div>

          <div class="rounded-lg bg-white border border-stone-300 px-2.5 py-2 shadow-2xs">
            <div class="text-[11px] font-bold text-stone-800 mb-1">上岸初始地形（带入石器时代）</div>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
              ${HABITAT_OPTIONS.map(o => {
                const active = (state.selectedHabitatId || 'valley') === o.id;
                return `
                  <button data-trait-group="habitat" data-trait-id="${o.id}" class="text-left px-2.5 py-1.5 rounded border transition ${active ? 'bg-amber-50 border-amber-600 text-stone-900 shadow-xs ring-1 ring-amber-500/40' : 'bg-stone-50/80 border-stone-200 hover:border-stone-400 text-stone-700'}">
                    <div class="text-xs font-bold flex items-center justify-between pointer-events-none"><span>${o.name}</span>${active ? '<span class="text-amber-700 text-[10px]">✓ 已选</span>' : ''}</div>
                    <div class="text-[10px] text-stone-600 mt-0.5 leading-tight pointer-events-none">${o.desc}</div>
                  </button>
                `;
              }).join('')}
            </div>
          </div>
        `;

        const pred = computePredictedSpecies();
        document.getElementById('predictedSpeciesName').textContent = pred.name;
        const bonusEl = document.getElementById('era0GenusBonusTag');
        if (bonusEl) bonusEl.textContent = `（当前加成：${selGenus.era0Desc}）`;
        const affBadge = document.getElementById('speciesAffinityBadge');
        if (affBadge) affBadge.textContent = `契合 ${selAff.stars} +${selAff.bonusPct}%`;

        const prevBtn = document.getElementById('btnPreviewSpecies3D');
        if (prevBtn) {
          prevBtn.textContent = previewSpecies3D ? '↺ 退出预览' : '👁 预览 3D 外观';
          prevBtn.className = previewSpecies3D
            ? 'px-2.5 py-1 rounded border border-teal-800 bg-teal-700 text-white text-xs font-semibold transition shadow-2xs'
            : 'px-2.5 py-1 rounded border border-teal-600 bg-white hover:bg-teal-50 text-teal-900 text-xs font-semibold transition shadow-2xs';
        }

        const finBtn = document.getElementById('btnFinalizeSpecies');
        const canFin = !!state.techs.sentience;
        finBtn.disabled = !canFin;
        finBtn.textContent = canFin
          ? (state.speciesFinalized ? '重新选定种族 →' : '选定种族 · 进入石器时代 →')
          : '需先研究「诞生智慧」';
      }

      function renderSpeciesSummary() {
        const card = document.getElementById('speciesSummaryCard');
        if (!state.speciesFinalized) {
          card.classList.add('hidden');
          return;
        }
        card.classList.remove('hidden');
        document.getElementById('speciesSummaryName').textContent = state.speciesFinalized.name;
        document.getElementById('speciesSummaryTraits').innerHTML = (state.speciesFinalized.traits || [])
          .map(t => `<div>• <strong>${t.name}</strong>：${t.desc}</div>`)
          .join('');
      }

      function renderQueue() {
        const maxQ = getMaxQueue();
        document.getElementById('queueCountBadge').textContent = `${state.queue.length}/${maxQ}`;
        const box = document.getElementById('queueList');
        if (!state.queue.length) {
          box.innerHTML = '<div class="text-stone-400 text-[10.5px] py-1.5 text-center bg-stone-50/70 rounded border border-dashed border-stone-200">空闲（按住 Q 点卡片可排队）</div>';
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
              <span class="mono text-[10px] ${tColor}">[${l.time}]</span>
              <span class="ml-1">${l.text}</span>
            </div>
          `;
        }).join('');
      }

      function renderStepper() {
        const stages = [
          { label: '细胞', done: !!state.techs.lipid_vesicle },
          { label: '原核', done: !!state.techs.rna_translation && !!state.techs.nucleic_replication },
          { label: '真核', done: !!state.techs.eukaryote },
          { label: '多细胞', done: !!state.techs.multicellular },
          { label: '智慧', done: !!state.techs.sentience }
        ];
        document.getElementById('eraStepper').innerHTML = stages.map(st => `
          <div class="rounded py-0.5 border text-[10px] font-semibold ${st.done ? 'bg-teal-700 text-amber-50 border-teal-800' : 'bg-stone-100 text-stone-500 border-stone-300/80'}">
            ${st.label}
          </div>
        `).join('');
      }

      function computeNextGoal() {
        if (state.activeCrisis === 'oxidation') return '⚠ 先研究「有氧呼吸」并解除氧气危机';
        if (state.activeCrisis === 'snowball') return '⚠ 攒 ATP 和生物质解除冰封危机';
        if (state.structures.membrane < 1) return '攒 14 RNA 造第 1 层「细胞膜」';
        if (!state.techs.lipid_vesicle) return '攒 22 RNA 研究「形成细胞」';
        if (!state.techs.rna_translation) return '点叠层石换 DNA，研究「合成蛋白质」';
        if (!state.techs.eukaryote) return '点出免疫与游动，升级「真核细胞」';
        if (!state.techs.multicellular) return '造线粒体攒 ATP，升级「多细胞生物」';
        if (!state.techs.sentience) return '长出中枢神经，研究「诞生智慧」';
        if (!state.speciesFinalized) return '去「种族」页选定你的上岸种族';
        return '史前通关！随时可复制存档进入石器时代';
      }

      function refreshFastUI() {
        renderResources();
        renderCrisisBanner();
        renderStepper();

        // Update badges cleanly without clobbering active mouse click targets!
        renderMutationsPanel(activeTab !== 'mutations');
        renderGenePanel(activeTab !== 'dna');
        renderTechTree(activeTab !== 'tree');
        if (activeTab === 'evolve') renderEvolveGrid(false);

        const s = state.structures;
        const actGenus = getActiveGenusDef();
        const actSp = getActiveSpeciesDef();
        const morphName = getOrganismStageLabel();
        document.getElementById('overlayStatus').textContent =
          `${morphName} · 膜 ${s.membrane} · 细胞器 ${s.organelle}` +
          (s.mitochondria > 0 ? ` · 线粒体 ${s.mitochondria}` : '');

        const doneTechs = Object.keys(state.techs).length;
        const pct = Math.min(100, Math.round((doneTechs / TECHS.length) * 90 + (state.speciesFinalized ? 10 : 0)));
        document.getElementById('statMilestonePct').textContent = `${pct}%`;
        document.getElementById('milestoneBar').style.width = `${pct}%`;
        document.getElementById('nextGoalText').textContent = computeNextGoal();

        document.getElementById('statGlobalMult').textContent = `${Math.round(getGlobalMultiplier() * 100)}%`;
        const lyso = state.structures.lysosome || 0;
        document.getElementById('statImmunity').textContent = lyso > 0 ? `自动 Lv.${lyso}` : '手动点击';
        const mutCnt = Object.values(state.mutations).filter(Boolean).length;
        document.getElementById('statMutationCount').textContent = `${mutCnt} / 3`;
        const gEl = document.getElementById('statActiveGenus');
        if (gEl) gEl.textContent = `${actGenus.shortName} · ${actSp.name}`;
        const spBadge = document.getElementById('speciesTabBadge');
        if (spBadge) {
          spBadge.textContent = state.speciesFinalized ? '✓' : (state.techs.sentience ? '可定型' : '12');
        }

        const season = SEASONS[state.seasonIdx] || SEASONS[0];
        document.getElementById('seasonBadge').textContent = `${season.name} · ${season.desc.split('，')[1] || ''}`;
        document.getElementById('elapsedTime').textContent = `${(state.ageMa / 100).toFixed(1)} 亿年前`;

        let stageLabel = '原初细胞';
        for (const t of TECHS) {
          if (state.techs[t.id] && t.stageLabel) stageLabel = t.stageLabel;
        }
        if (state.speciesFinalized) stageLabel = state.speciesFinalized.name;
        document.getElementById('stageBadge').textContent = stageLabel;

        const buffEl = document.getElementById('statBuffStatus');
        if (state.activeCrisis) {
          buffEl.textContent = state.activeCrisis === 'oxidation' ? '⚠ 氧毒受抑' : '❄ 冰期受抑';
          buffEl.className = 'mono font-bold text-rose-700';
        } else if (state.activeBuff && state.activeBuff.remainingSec > 0) {
          buffEl.textContent = `${state.activeBuff.name} (${Math.ceil(state.activeBuff.remainingSec)}s)`;
          buffEl.className = 'mono font-bold text-amber-700';
        } else {
          buffEl.textContent = season.envLabel;
          buffEl.className = 'mono text-stone-600';
        }

        // Live-refresh Hover Inspector countdown!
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
       * 7. LIVE FORMULA INSPECTOR
       * ===================================================================== */
      function setInspector(title, tag, desc, meta) {
        document.getElementById('hoverTitle').textContent = title;
        document.getElementById('hoverTag').textContent = tag;
        document.getElementById('hoverDesc').textContent = desc;
        document.getElementById('hoverMeta').innerHTML = meta;
      }

      function inspectStructure(structId) {
        const def = STRUCTURES.find(s => s.id === structId);
        if (!def) return;
        const bulk = getBulkInfo(def);
        const capBlock = isCapBlocked(bulk.cost);
        const wait = estimateWaitSeconds(bulk.cost);
        let waitStr = '';
        if (capBlock) {
          waitStr = `<span class="text-rose-700 font-bold">装不下：先提高 ${RESOURCES[capBlock].name} 上限</span>`;
        } else if (bulk.affordable) {
          waitStr = `<span class="text-teal-800 font-semibold">够造 ×${bulk.count}（按住 Q 可排队）</span>`;
        } else if (wait === null) {
          waitStr = '还没自动产出，先点画面里的地标手采';
        } else {
          waitStr = `大约再等 ${Math.ceil(wait)} 秒攒够`;
        }
        setInspector(
          `${def.name} (${state.structures[def.id] || 0} 级)`,
          `涨价 ×${getEffectiveScale(def)}`,
          `${def.desc}（${def.effectDesc}）`,
          waitStr
        );
      }

      function inspectTech(techId) {
        const t = TECHS.find(x => x.id === techId);
        if (!t) return;
        const wait = estimateWaitSeconds(t.cost);
        const meta = state.techs[t.id]
          ? '✓ 已研究'
          : (canAfford(t.cost) ? '资源已够，点击立刻研究' : (wait && isFinite(wait) ? `大约还差 ${Math.ceil(wait)} 秒` : '先攒对应资源或扩上限'));
        setInspector(t.name, '突破', t.desc, meta);
      }

      function inspectResource(resId) {
        const r = RESOURCES[resId];
        if (!r) return;
        const rates = getRates();
        const caps = getCaps();
        setInspector(
          `${r.name}（${r.sub}）`,
          '资源',
          `当前 ${fmt(state.resources[resId] || 0)} / 上限 ${fmt(caps[resId])}。`,
          `每秒 +${fmt(rates[resId] || 0)} · 总倍率 ${Math.round(getGlobalMultiplier() * 100)}%`
        );
      }

      function inspectLandmark(lmId) {
        const mult = getClickBonusMult();
        if (lmId === 'rna_vent') {
          const gain = (state.techs.lipid_vesicle ? 2 : 1) * mult;
          setInspector('海底热泉', '可点击', '冒着热气与矿物质的海底火山口，周围长满红头管虫。', `左键点击：+${fmt(gain)} RNA`);
        } else if (lmId === 'protein') {
          setInspector('矿物晶洞', '可点击', '紫晶与黄玉晶簇，能帮小分子快速拼成蛋白质。', `左键点击：花 1.5 RNA 合成 +${fmt(1.1 * mult)} 蛋白质`);
        } else if (lmId === 'dna') {
          const rnaNeed = state.techs.nucleic_replication ? 1.2 : 2;
          const dnaGain = (state.techs.nucleic_replication ? 1.5 : 1) * mult;
          setInspector('叠层石礁', '可点击', '蓝藻一层层堆出来的圆礁，正往水里冒氧气泡。', `左键点击：花 ${rnaNeed} RNA 合成 +${fmt(dnaGain)} DNA`);
        } else if (lmId === 'biomass') {
          setInspector('浅滩小岛', '可点击', '刚长出绿苔藓、小蕨草和瀑布的岸边，是动物上岸的起点。', `左键点击：花 2 ATP 采集 +${fmt(1.4 * mult)} 生物质`);
        } else if (lmId === 'phage') {
          setInspector('来袭病毒', '敌人', '正在偷吸你的 RNA 和 DNA！', `快点它消灭（剩 ${predator.hp}/${predator.maxHp} 下），能反抢一笔基因资源`);
        } else if (lmId === 'vesicle') {
          setInspector('金色营养泡', '限时奖励', '顺着水流漂过的营养团，别让它溜走。', '点击拾取：拿一笔 RNA/DNA，并加速 18 秒！');
        } else if (lmId === 'cell') {
          if (previewSpecies3D || state.speciesFinalized) {
            const sp = getActiveSpeciesDef();
            const g = getActiveGenusDef();
            setInspector(
              sp.name,
              g.name,
              `${sp.lore} 优点：${sp.posTraits.map(p => p.name).join('、')}；短板：${sp.negTrait.name}。`,
              `当前加成：${g.era0Desc} · 左键点击：放大进入细胞内部`
            );
          } else {
            const isVert = !!state.techs.nervous_system || !!state.techs.sentience;
            setInspector(
              isVert ? '早期四足鱼' : '你的细胞',
              '主角',
              isVert ? '长出了鱼鳍、外鳃和四条小短腿，离爬上陆地只有一步之遥。' : '你的细胞里装着基因、核糖体和各种细胞器，数量越多，里面越热闹。',
              '左键点击：放大进入细胞内部'
            );
          }
        }
      }

      function refreshActiveInspector() {
        if (!hoveredTarget) return;
        if (hoveredTarget.kind === 'struct') inspectStructure(hoveredTarget.id);
        else if (hoveredTarget.kind === 'tech') inspectTech(hoveredTarget.id);
        else if (hoveredTarget.kind === 'res') inspectResource(hoveredTarget.id);
        else if (hoveredTarget.kind === 'landmark') inspectLandmark(hoveredTarget.id);
        else if (hoveredTarget.kind === 'cellpart') inspectCellPart(hoveredTarget.id);
      }

      /* =====================================================================
       * 8. SAVE / LOAD, OFFLINE GAINS & MULTI-STAGE VISUAL VERIFICATION HOOKS
       * ===================================================================== */
      function encodeSave() {
        state.lastSavedAt = Date.now();
        return btoa(unescape(encodeURIComponent(JSON.stringify(state))));
      }

      function decodeSave(str) {
        return JSON.parse(decodeURIComponent(escape(atob(str.trim()))));
      }

      function hydrateLoadedState(parsed) {
        const fresh = createDefaultState();
        state = Object.assign(fresh, parsed);
        state.resources = Object.assign(createDefaultState().resources, parsed.resources || {});
        state.unlockedRes = Object.assign(createDefaultState().unlockedRes, parsed.unlockedRes || {});
        state.structures = Object.assign(createDefaultState().structures, parsed.structures || {});
        state.mutations = Object.assign(createDefaultState().mutations, parsed.mutations || {});
        state.resolvedCrises = Object.assign({}, parsed.resolvedCrises || {});
        state.geneAlloc = Object.assign(createDefaultState().geneAlloc, parsed.geneAlloc || {});
        state.traits = Object.assign(createDefaultState().traits, parsed.traits || {});
        state.techs = Object.assign({}, parsed.techs || {});
        state.queue = Array.isArray(parsed.queue) ? parsed.queue : [];
        state.logs = Array.isArray(parsed.logs) && parsed.logs.length ? parsed.logs : fresh.logs;

        if (!state.selectedSpeciesId || !SPECIES_CATALOG.some(s => s.id === state.selectedSpeciesId)) {
          state.selectedSpeciesId = 'homo_sapiens';
        }
        if (!state.selectedHabitatId) state.selectedHabitatId = state.traits.habitat || 'valley';
        document.getElementById('chkQueueMode').checked = !!state.queueMode;
        document.getElementById('btnPause').textContent = state.paused ? '继续' : '暂停';
        document.getElementById('btnSpeed').textContent = `${state.speed || 1}x`;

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
              addLog(`离线演化结算（${Math.round(offlineSec)} 秒）：细胞群落在浅海中持续代谢积累了生化资源。`, 'info');
            }
          }
        }
      }

      function saveGame() {
        try { localStorage.setItem(SAVE_KEY, encodeSave()); } catch (_) {}
      }

      function loadGame() {
        try {
          let raw = localStorage.getItem(SAVE_KEY);
          if (!raw) {
            for (const k of LEGACY_KEYS) {
              raw = localStorage.getItem(k);
              if (raw) break;
            }
          }
          if (!raw) return;
          const parsed = decodeSave(raw);
          if (parsed && parsed.resources && parsed.structures) {
            hydrateLoadedState(parsed);
          }
        } catch (_) {}
      }

      // Deterministic visual verification presets
      window.__epochLoadStage = function (preset) {
        if (preset === 'prokaryote_shell') {
          state.techs = { lipid_vesicle: true, rna_translation: true, nucleic_replication: true, motility: true };
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: false, biomass: false };
          state.structures = { membrane: 4, organelle: 4, ribosome: 3, nucleus: 0, lysosome: 0, flagellum: 2, mitochondria: 0, colony: 0, neural: 0 };
          state.resources = { rna: 180, dna: 95, protein: 48, atp: 0, biomass: 0 };
          state.mutations = { tier1: 'silicate_wall', tier2: null, tier3: null };
          state.activeCrisis = null;
          state.ageMa = 3280.0;
        } else if (preset === 'crisis_phage') {
          state.techs = { lipid_vesicle: true, rna_translation: true, nucleic_replication: true, innate_immunity: true, motility: true, eukaryote: true };
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: false, biomass: false };
          state.structures = { membrane: 5, organelle: 6, ribosome: 4, nucleus: 3, lysosome: 2, flagellum: 2, mitochondria: 3, colony: 0, neural: 0 };
          state.resources = { rna: 390, dna: 185, protein: 125, atp: 0, biomass: 0 };
          state.mutations = { tier1: 'fluid_membrane', tier2: 'phagocytosis', tier3: null };
          state.activeCrisis = 'oxidation';
          state.ageMa = 2410.5;
          predator.active = true;
          predator.hp = 3; predator.maxHp = 3;
          predator.x = 232; predator.y = 123;
          vesicle.active = true; vesicle.x = 160; vesicle.y = 144;
        } else if (preset === 'cambrian_bilateral') {
          state.techs = { lipid_vesicle: true, rna_translation: true, nucleic_replication: true, innate_immunity: true, motility: true, eukaryote: true, aerobic_respiration: true, multicellular: true };
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: true, biomass: true };
          state.structures = { membrane: 8, organelle: 8, ribosome: 6, nucleus: 5, lysosome: 3, flagellum: 3, mitochondria: 5, colony: 4, neural: 0 };
          state.resources = { rna: 880, dna: 460, protein: 350, atp: 310, biomass: 210 };
          state.mutations = { tier1: 'fluid_membrane', tier2: 'phagocytosis', tier3: 'bilateral' };
          state.resolvedCrises = { oxidation: true, snowball: true };
          state.activeCrisis = null;
          state.ageMa = 565.0;
        } else if (preset === 'snowball_colony') {
          state.techs = { lipid_vesicle: true, rna_translation: true, nucleic_replication: true, innate_immunity: true, motility: true, eukaryote: true, aerobic_respiration: true, multicellular: true };
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: true, biomass: true };
          state.structures = { membrane: 8, organelle: 9, ribosome: 6, nucleus: 5, lysosome: 3, flagellum: 3, mitochondria: 5, colony: 5, neural: 0 };
          state.resources = { rna: 780, dna: 410, protein: 320, atp: 290, biomass: 185 };
          state.mutations = { tier1: 'silicate_wall', tier2: 'chemosynthesis', tier3: 'radial' };
          state.resolvedCrises = { oxidation: true };
          state.activeCrisis = 'snowball';
          state.ageMa = 715.0;
        } else if (preset === 'late_vertebrate') {
          TECHS.forEach(t => { state.techs[t.id] = true; });
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: true, biomass: true };
          state.structures = { membrane: 10, organelle: 11, ribosome: 7, nucleus: 6, lysosome: 4, flagellum: 4, mitochondria: 6, colony: 5, neural: 4 };
          state.resources = { rna: 1250, dna: 680, protein: 540, atp: 610, biomass: 490 };
          state.mutations = { tier1: 'fluid_membrane', tier2: 'chemosynthesis', tier3: 'bilateral' };
          state.resolvedCrises = { oxidation: true, snowball: true };
          state.activeCrisis = null;
          state.traits = { metabolism: 'omnivore', habitat: 'valley', social: 'curious' };
          state.ageMa = 538.0;
          state.selectedSpeciesId = 'homo_sapiens';
        } else if (preset && preset.startsWith('species_')) {
          const spId = preset.replace('species_', '');
          TECHS.forEach(t => { state.techs[t.id] = true; });
          state.unlockedRes = { rna: true, dna: true, protein: true, atp: true, biomass: true };
          state.structures = { membrane: 10, organelle: 11, ribosome: 7, nucleus: 6, lysosome: 4, flagellum: 4, mitochondria: 6, colony: 5, neural: 4 };
          state.mutations = { tier1: 'fluid_membrane', tier2: 'phagocytosis', tier3: 'bilateral' };
          state.resolvedCrises = { oxidation: true, snowball: true };
          state.ageMa = 415.0;
          state.selectedSpeciesId = spId;
          previewSpecies3D = true;
          activeTab = 'species';
          document.querySelectorAll('.evolve-tab').forEach(b => {
            b.classList.toggle('active', b.getAttribute('data-tab') === 'species');
          });
          ['panelEvolve', 'panelMutations', 'panelDna', 'panelTree'].forEach(pid => {
            document.getElementById(pid).classList.add('hidden');
            document.getElementById(pid).classList.remove('flex');
          });
          document.getElementById('panelSpecies').classList.remove('hidden');
          const hp = getHeroWorldPos();
          panU = hp.x; panV = hp.y; camZoom = 1.48;
          updateCamera3DTransform();
        }
        renderAllPanels(true);
        renderPixelScene(performance.now(), 0.016, true);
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

      function openCeremonyModal(spec) {
        const modal = document.getElementById('ceremonyModal');
        document.getElementById('ceremonyTitle').textContent = `【${spec.name}】正式走上陆地！`;
        document.getElementById('ceremonyDesc').textContent =
          `熬过氧气危机与全球冰封，在 ${(state.ageMa / 100).toFixed(1)} 亿年前成功上岸。复制下方存档码即可带入石器时代。`;
        document.getElementById('ceremonyStats').innerHTML = `
          <div><div class="text-stone-500">上岸年代</div><div class="mono font-bold text-teal-800 mt-0.5">${(state.ageMa / 100).toFixed(1)} 亿年前</div></div>
          <div><div class="text-stone-500">已完成突破</div><div class="mono font-bold text-amber-800 mt-0.5">${Object.keys(state.techs).length} / ${TECHS.length}</div></div>
          <div><div class="text-stone-500">已选突变</div><div class="mono font-bold text-stone-800 mt-0.5">${Object.values(state.mutations).filter(Boolean).length} / 3</div></div>
        `;
        document.getElementById('ceremonyFeedback').textContent = '';
        modal.classList.remove('hidden');
        modal.classList.add('flex');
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
          state.ageMa = Math.max(535, state.ageMa - dt * 3.8);

          state.seasonTimer += dt;
          if (state.seasonTimer >= 40) {
            state.seasonTimer %= 40;
            state.seasonIdx = (state.seasonIdx + 1) % SEASONS.length;
            const s = SEASONS[state.seasonIdx];
            addLog(`浅海潮汐转换至「${s.name}」：${s.desc}。`, 'info');
          }

          const rates = getRates();
          for (const k of Object.keys(RESOURCES)) {
            if (rates[k] > 0) addResource(k, rates[k] * dt);
          }

          if (state.activeBuff && state.activeBuff.remainingSec > 0) {
            state.activeBuff.remainingSec -= dt;
            if (state.activeBuff.remainingSec <= 0) state.activeBuff = null;
          }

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

        document.getElementById('btnSynthRna').addEventListener('click', () => clickRna());
        document.getElementById('btnSynthDna').addEventListener('click', () => clickDna());
        document.getElementById('btnResolveCrisis').addEventListener('click', resolveActiveCrisis);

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
          if (isDraggingCam) return;
          const { wx, wy } = screenClientToWorld(e.clientX, e.clientY);
          if (cellView.mode !== 'world') {
            if (cellView.mode === 'cell') {
              const ch = hitTestCell(wx, wy);
              cellView.hoverId = ch;
              if (ch) {
                hoveredTarget = { kind: 'cellpart', id: ch };
                inspectCellPart(ch);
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
            inspectLandmark(hit);
            pxCanvas.style.cursor = 'pointer';
            return;
          }
          hoveredLandmarkAction = null;
          pxCanvas.style.cursor = '';
        });
        pxCanvas.addEventListener('mouseleave', () => {
          hoveredLandmarkAction = null;
          cellView.hoverId = null;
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
          const hp = getHeroWorldPos();
          const worldTargets = {
            vent:    { u: 82,   v: 98,   zoom: 1.65, lm: 'rna_vent' },
            cell:    { u: hp.x, v: hp.y, zoom: 1.62, lm: 'cell' },
            mineral: { u: 92,   v: 136,  zoom: 1.75, lm: 'protein' },
            reef:    { u: 283,  v: 142,  zoom: 1.62, lm: 'dna' },
            shore:   { u: 340,  v: 107,  zoom: 1.60, lm: 'biomass' }
          };
          const wt = worldTargets[key];
          if (!wt) return;
          camGlideTarget = { u: wt.u, v: wt.v, zoom: wt.zoom };
          hoveredTarget = { kind: 'landmark', id: wt.lm };
          inspectLandmark(wt.lm);
        });

        pxCanvas.addEventListener('click', handlePixelCanvasClick);
        const btnCycleEp = document.getElementById('btnCycleSceneEpoch');
        if (btnCycleEp) {
          btnCycleEp.addEventListener('click', (e) => {
            sceneEpochOverride = (sceneEpochOverride + 1) % 6;
            const names = ['环境: 实时', '预览: 1·荒芜', '预览: 2·叠层石', '预览: 3·海藻', '预览: 4·珊瑚', '预览: 5·绿洲'];
            e.target.textContent = names[sceneEpochOverride];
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

        const panelEvolve = document.getElementById('panelEvolve');
        panelEvolve.addEventListener('click', (e) => {
          const sBtn = e.target.closest('[data-struct]');
          if (sBtn) { handleStructureAction(sBtn.getAttribute('data-struct'), false); return; }
          const tBtn = e.target.closest('[data-quicktech]');
          if (tBtn) { handleTechAction(tBtn.getAttribute('data-quicktech'), false); }
        });

        panelEvolve.addEventListener('mouseover', (e) => {
          const sBtn = e.target.closest('[data-struct]');
          if (sBtn) {
            hoveredTarget = { kind: 'struct', id: sBtn.getAttribute('data-struct') };
            inspectStructure(hoveredTarget.id);
            return;
          }
          const tBtn = e.target.closest('[data-quicktech]');
          if (tBtn) {
            hoveredTarget = { kind: 'tech', id: tBtn.getAttribute('data-quicktech') };
            inspectTech(hoveredTarget.id);
          }
        });

        document.getElementById('mutationTiersList').addEventListener('click', (e) => {
          const btn = e.target.closest('[data-mut-tier]');
          if (!btn || btn.disabled) return;
          chooseMutation(btn.getAttribute('data-mut-tier'), btn.getAttribute('data-mut-opt'));
        });

        document.getElementById('resourceList').addEventListener('mouseover', (e) => {
          const row = e.target.closest('[data-hover-res]');
          if (!row) return;
          hoveredTarget = { kind: 'res', id: row.getAttribute('data-hover-res') };
          inspectResource(hoveredTarget.id);
        });

        document.getElementById('geneChannelsList').addEventListener('click', (e) => {
          const inc = e.target.closest('[data-gene-inc]');
          if (inc) { adjustGene(inc.getAttribute('data-gene-inc'), 1); return; }
          const dec = e.target.closest('[data-gene-dec]');
          if (dec) { adjustGene(dec.getAttribute('data-gene-dec'), -1); }
        });

        document.getElementById('techTreeSvg').addEventListener('click', (e) => {
          const g = e.target.closest('[data-tech]');
          if (!g) return;
          const id = g.getAttribute('data-tech');
          if (state.selectedTechId === id) {
            handleTechAction(id, false);
          } else {
            state.selectedTechId = id;
            hoveredTarget = { kind: 'tech', id };
            inspectTech(id);
            AudioFX.tap(500, 0.035, 'triangle', 0.03);
            renderTechTree(false);
          }
        });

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

        document.getElementById('speciesCardsGrid').addEventListener('click', (e) => {
          const card = e.target.closest('[data-select-species]');
          if (!card) return;
          const spId = card.getAttribute('data-select-species');
          state.selectedSpeciesId = spId;
          const sp = SPECIES_CATALOG.find(x => x.id === spId) || SPECIES_CATALOG[0];
          const g = GENERA.find(x => x.id === sp.genusId) || GENERA[0];
          AudioFX.tap(560, 0.045, 'triangle', 0.038);
          hoveredTarget = { kind: 'landmark', id: 'cell' };
          setInspector(
            `${sp.name}（${sp.clade}）`,
            g.name,
            `${sp.lore} 优势：${sp.posTraits.map(p => p.name).join('、')}；代价：${sp.negTrait.name}。`,
            `已切换演化定向加成：${g.era0Desc}`
          );
          if (previewSpecies3D) {
            const hp = getHeroWorldPos();
            camGlideTarget = { u: hp.x, v: hp.y, zoom: 1.52 };
          }
          renderSpeciesPanel();
          syncOrganism3DVoxels();
          refreshFastUI();
        });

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

        document.getElementById('traitChoicesContainer').addEventListener('click', (e) => {
          const btn = e.target.closest('[data-trait-group]');
          if (!btn) return;
          const val = btn.getAttribute('data-trait-id');
          state.selectedHabitatId = val;
          state.traits[btn.getAttribute('data-trait-group')] = val;
          AudioFX.tap(540, 0.045, 'triangle', 0.035);
          renderSpeciesPanel();
        });

        document.getElementById('btnFinalizeSpecies').addEventListener('click', () => {
          if (!state.techs.sentience) return;
          const spec = computePredictedSpecies();
          if (!spec) return;
          state.speciesFinalized = spec;
          previewSpecies3D = false;
          AudioFX.chord();
          setFocusBtnHighlight('cell');
          { const hp = getHeroWorldPos(); camGlideTarget = { u: hp.x, v: hp.y, zoom: 1.48 }; }
          addLog(`已锁定物种【${spec.name}】（${spec.genusName} · 契合加成 +${spec.affinityBonusPct}%），随时可进入石器时代！`, 'milestone');
          saveGame();
          renderSpeciesPanel();
          renderSpeciesSummary();
          syncOrganism3DVoxels();
          openCeremonyModal(spec);
          refreshFastUI();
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
            activeTab = btn.getAttribute('data-tab');
            document.querySelectorAll('.evolve-tab').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            document.getElementById('panelEvolve').classList.toggle('hidden', activeTab !== 'evolve');
            document.getElementById('panelMutations').classList.toggle('hidden', activeTab !== 'mutations');
            document.getElementById('panelDna').classList.toggle('hidden', activeTab !== 'dna');
            document.getElementById('panelTree').classList.toggle('hidden', activeTab !== 'tree');
            document.getElementById('panelTree').classList.toggle('flex', activeTab === 'tree');
            document.getElementById('panelSpecies').classList.toggle('hidden', activeTab !== 'species');

            if (activeTab === 'tree') {
              const curSel = TECHS.find(t => t.id === state.selectedTechId);
              if (!curSel || state.techs[curSel.id]) {
                const nextAvail = TECHS.find(t => isTechAvailable(t));
                if (nextAvail) state.selectedTechId = nextAvail.id;
              }
            }
            renderAllPanels(true);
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
          state = createDefaultState();
          predator.active = false;
          vesicle.active = false;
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
      }

      window.onload = function () {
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
