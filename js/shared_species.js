// 星火 · 跨时代共享物种 / 类群 / 地形 / 早期印记表（供第 1 时代及后续时代共用）
(function () {
  'use strict';

  const KINGDOM_NAMES = {
    animal: '动物',
    plant: '植物',
    fungi: '真菌'
  };

  const GENERA = [
    {
      id: 'humanoid', kingdom: 'animal',
      name: '类人', shortName: '类人', latin: '灵长支系',
      badgeCls: 'bg-amber-100 text-amber-900 border-amber-300',
      sharedTrait: { name: '双手灵巧', desc: '做工具和盖房快 12%，什么地形都能住。' },
      era0Desc: 'DNA 与神经产出 +12%',
      era0Fx: { rate_dna: 1.12 }
    },
    {
      id: 'carnivora', kingdom: 'animal',
      name: '兽类', shortName: '兽类', latin: '食肉哺乳系',
      badgeCls: 'bg-orange-100 text-orange-900 border-orange-300',
      sharedTrait: { name: '嗅觉灵敏', desc: '打猎与探路收益 +18%，风雪天不受影响。' },
      era0Desc: '手动采集与杀病毒奖励 +22%',
      era0Fx: { click: 1.22, loot: 1.22 }
    },
    {
      id: 'reptilian', kingdom: 'animal',
      name: '爬行类', shortName: '爬行', latin: '鳞甲变温系',
      badgeCls: 'bg-emerald-100 text-emerald-900 border-emerald-300',
      sharedTrait: { name: '厚鳞耐旱', desc: '口粮和饮水省 18%，天生鳞片减伤 15%。' },
      era0Desc: '资源上限 +12% · 外敌袭扰少 30%',
      era0Fx: { cap_all: 1.12, drain: 0.7 }
    },
    {
      id: 'avian', kingdom: 'animal',
      name: '鸟类', shortName: '鸟类', latin: '中空羽翼系',
      badgeCls: 'bg-sky-100 text-sky-900 border-sky-300',
      sharedTrait: { name: '轻骨远视', desc: '盖房省石料 20%，视野和预警范围翻倍。' },
      era0Desc: 'ATP +15% · 鞭毛加速 +15%',
      era0Fx: { rate_atp: 1.15 }
    },
    {
      id: 'insectoid', kingdom: 'animal',
      name: '节肢', shortName: '节肢', latin: '外骨骼系',
      badgeCls: 'bg-lime-100 text-lime-900 border-lime-300',
      sharedTrait: { name: '甲壳分工', desc: '建筑涨价更慢，人再多也不容易乱。' },
      era0Desc: '蛋白质 +12% · 器官涨价慢 4%',
      era0Fx: { rate_protein: 1.12, scale: 0.96 }
    },
    {
      id: 'aquatic_symbiotic', kingdom: 'animal',
      name: '水栖', shortName: '水栖', latin: '海洋智慧系',
      badgeCls: 'bg-teal-100 text-teal-900 border-teal-300',
      sharedTrait: { name: '亲水体质', desc: '海边捕捞 +25%，生物合成快 15%。' },
      era0Desc: 'RNA 与生物质 +12%',
      era0Fx: { rate_rna: 1.12, rate_biomass: 1.12 }
    },
    {
      id: 'amphibian', kingdom: 'animal',
      name: '两栖', shortName: '两栖', latin: '湿皮两栖系',
      badgeCls: 'bg-cyan-100 text-cyan-900 border-cyan-300',
      sharedTrait: { name: '水陆两栖', desc: '水边和陆上都能住，捕鱼和采集 +12%。' },
      era0Desc: 'RNA 与 ATP +10%',
      era0Fx: { rate_rna: 1.1, rate_atp: 1.1 }
    },
    {
      id: 'plant', kingdom: 'plant',
      name: '植物', shortName: '植物', latin: '光合扎根系',
      badgeCls: 'bg-green-100 text-green-900 border-green-300',
      sharedTrait: { name: '光合作用', desc: '晒太阳就能长，口粮需求 -25%，但很难搬家。' },
      era0Desc: 'ATP 与生物质 +12%',
      era0Fx: { rate_atp: 1.12, rate_biomass: 1.12 }
    },
    {
      id: 'fungi', kingdom: 'fungi',
      name: '真菌', shortName: '真菌', latin: '分解菌网系',
      badgeCls: 'bg-yellow-100 text-yellow-900 border-yellow-300',
      sharedTrait: { name: '分解循环', desc: '垃圾和尸体都能变成养料，仓库损耗 -30%。' },
      era0Desc: '资源上限 +10% · 拾取 +20%',
      era0Fx: { cap_all: 1.1, loot: 1.2 }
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

  const HABITAT_OPTIONS = [
    { id: 'valley',   evolveBiome: 'grassland', name: '河谷平原', desc: '水草肥美：种地 +20%，最容易建村定居。' },
    { id: 'coastal',  evolveBiome: 'oceanic',   name: '海湾浅滩', desc: '海产丰富：捕鱼与后期钛铁 +12%，打猎毛皮 -5%。' },
    { id: 'highland', evolveBiome: 'volcanic',  name: '火山矿区', desc: '矿脉外露：铜矿 +12%、铁矿 +8%，种地 -10%。' },
    { id: 'savanna',  evolveBiome: 'savanna',   name: '稀树草原', desc: '兽群成片：打猎 +18%、种地 +10%，砍树 -20%。' },
    { id: 'taiga',    evolveBiome: 'taiga',     name: '寒带森林', desc: '大片林海：人口增长 +25%、砍树 +10%，油气 -8%。' },
    { id: 'desert',   evolveBiome: 'desert',    name: '干旱荒漠', desc: '遍地石头：采石 +20%，树少导致砍树 -25%。' }
  ];

  const EARLY_IMPRINTS = [
    {
      id: 'fluid_membrane',
      group: 'imprint1',
      groupTitle: '外膜印记',
      name: '柔软薄皮',
      desc: '表皮薄，吸收养分更快。',
      effectDesc: '史前 RNA 与蛋白质 +22%',
      stoneEffectDesc: '全局采集产出 +8%，手动采集 +12%'
    },
    {
      id: 'silicate_wall',
      group: 'imprint1',
      groupTitle: '外膜印记',
      name: '坚硬外壳',
      desc: '体表硬壳骨刺，耐撞防偷。',
      effectDesc: '史前资源上限 +30%，病毒偷取减半',
      stoneEffectDesc: '仓库全资源上限 +15%，袭扰损失 -15%'
    },
    {
      id: 'chemosynthesis',
      group: 'imprint2',
      groupTitle: '代谢印记',
      name: '化能合成',
      desc: '依托地热矿物供能，耐寒抗冻。',
      effectDesc: '史前不怕冰封，ATP 与 RNA +25%',
      stoneEffectDesc: '冬季严寒不减产，采石 +8%、采铜 +10%'
    },
    {
      id: 'heterotrophy',
      group: 'imprint2',
      groupTitle: '代谢印记',
      name: '异养吞食',
      desc: '主动觅食捕猎，行动迅捷。',
      effectDesc: '史前拾取奖励翻倍，点击 +45%',
      stoneEffectDesc: '打猎与探路收益 +15%，手动采集 +15%'
    }
  ];

  const AQUATIC_SET = new Set(['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']);
  const CARNIVORE_SET = new Set(['lupine', 'felid', 'mantis']);
  const FUNGI_SET = new Set(['lichenoid', 'mycelial', 'agaric']);
  const PLANT_SET = new Set(['laminarian', 'arborean', 'cactoid', 'dionaean']);
  const AVIAN_SET = new Set(['corvid', 'pterosaur']);

  const SPECIES_BY_ID = Object.fromEntries(SPECIES_CATALOG.map(s => [s.id, s]));
  const GENERA_BY_ID = Object.fromEntries(GENERA.map(g => [g.id, g]));
  const HABITAT_BY_ID = Object.fromEntries(HABITAT_OPTIONS.map(h => [h.id, h]));
  const IMPRINT_BY_ID = Object.fromEntries(EARLY_IMPRINTS.map(i => [i.id, i]));

  function toId(idOrObj) {
    if (!idOrObj) return '';
    return typeof idOrObj === 'string' ? idOrObj : (idOrObj.speciesId || idOrObj.id || '');
  }

  function getSpeciesById(id) {
    return SPECIES_BY_ID[toId(id)] || null;
  }

  function getGenusById(id) {
    return GENERA_BY_ID[id] || null;
  }

  function getHabitatById(id) {
    return HABITAT_BY_ID[id] || null;
  }

  function getEarlyImprintById(id) {
    return IMPRINT_BY_ID[id] || null;
  }

  function isAquaticSpecies(idOrObj) {
    return AQUATIC_SET.has(toId(idOrObj));
  }

  function isCarnivoreSpecies(idOrObj) {
    return CARNIVORE_SET.has(toId(idOrObj));
  }

  function isFungiSpecies(idOrObj) {
    return FUNGI_SET.has(toId(idOrObj));
  }

  function isPlantSpecies(idOrObj) {
    return PLANT_SET.has(toId(idOrObj));
  }

  function isAvianSpecies(idOrObj) {
    return AVIAN_SET.has(toId(idOrObj));
  }

  function getRecommendedHabitat(spOrId) {
    const sp = typeof spOrId === 'string' ? getSpeciesById(spOrId) : spOrId;
    if (!sp) return 'valley';
    if (isAquaticSpecies(sp.id) || sp.move === 'swim' || sp.move === 'sessile_water' || sp.genusId === 'aquatic_symbiotic') return 'coastal';
    if (sp.id === 'cactoid') return 'desert';
    if (sp.id === 'homo_borealis' || sp.id === 'lichenoid') return 'taiga';
    if (sp.id === 'lupine' || sp.id === 'felid') return 'savanna';
    if (sp.id === 'gecko') return 'highland';
    return 'valley';
  }

  function getSpeciesSpriteUri(spOrId) {
    const sp = typeof spOrId === 'string' ? getSpeciesById(spOrId) : spOrId;
    const paths = window.STARFIRE_ASSET_PATHS || {};
    if (!sp) return '';
    return paths[sp.id] || (sp.heroSprite && paths[sp.heroSprite]) || '';
  }

  function normalizeOrigin(raw, sourceLabel) {
    if (!raw || typeof raw !== 'object') return null;
    // Support either an era0Result object or a full Era 0 save object
    let src = raw;
    if (raw.era0Result && typeof raw.era0Result === 'object') {
      src = raw.era0Result;
    } else if (!raw.speciesId && raw.speciesFinalized && raw.speciesFinalized.speciesId) {
      src = raw.speciesFinalized;
    } else if (!raw.speciesId && raw.techs && typeof raw.techs === 'object') {
      // Try finding a leaf species in raw.techs
      const found = SPECIES_CATALOG.find(sp => raw.techs['leaf_' + sp.id]);
      if (found) {
        const earlyIds = EARLY_IMPRINTS.filter(imp => raw.techs[imp.id]).map(imp => imp.id);
        src = {
          speciesId: found.id,
          habitat: raw.selectedHabitatId || getRecommendedHabitat(found),
          imprints: earlyIds,
          crisesSurvived: Object.keys(raw.resolvedCrises || {}).filter(k => raw.resolvedCrises[k]),
          ageMa: raw.ageMa || 0
        };
      }
    }

    const sp = getSpeciesById(src.speciesId);
    if (!sp) return null;
    const genus = getGenusById(sp.genusId) || GENERA[0];
    const hab = getHabitatById(src.habitat || src.habitatId) || getHabitatById(getRecommendedHabitat(sp)) || HABITAT_OPTIONS[0];

    const rawImprints = Array.isArray(src.imprints) ? src.imprints : [];
    const imprintIds = [];
    const seen = new Set();
    for (const item of rawImprints) {
      const id = typeof item === 'string' ? item : (item && item.id);
      if (id && !seen.has(id)) {
        seen.add(id);
        imprintIds.push(id);
      }
    }
    const crises = Array.isArray(src.crisesSurvived) ? src.crisesSurvived.filter(Boolean) : [];

    return {
      speciesId: sp.id,
      speciesName: sp.name,
      genusId: genus.id,
      genusName: genus.name,
      kingdom: src.kingdom || genus.kingdom || 'animal',
      habitat: hab.id,
      habitatName: hab.name,
      habitatBiome: hab.evolveBiome,
      imprints: imprintIds,
      crisesSurvived: crises,
      ageMa: typeof src.ageMa === 'number' && isFinite(src.ageMa) ? src.ageMa : 0.2,
      source: sourceLabel || src.source || 'quick'
    };
  }

  window.STARFIRE_SHARED = {
    KINGDOM_NAMES,
    GENERA,
    SPECIES_CATALOG,
    HABITAT_OPTIONS,
    EARLY_IMPRINTS,
    getSpeciesById,
    getGenusById,
    getHabitatById,
    getEarlyImprintById,
    isAquaticSpecies,
    isCarnivoreSpecies,
    isFungiSpecies,
    isPlantSpecies,
    isAvianSpecies,
    getRecommendedHabitat,
    getSpeciesSpriteUri,
    normalizeOrigin
  };
})();
