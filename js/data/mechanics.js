// 星火 Sim Core V2 · 奇观、政体、邻邦行省、自定义优先级电网模块、易物、探路、零剧透理念、抉择事件与声望 CRISPR 目录
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.mechanics = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // =========================================================================
  // 1. 三座可选永久四阶奇观（铁器奇观精钢已从 17,200 重构平衡至 4,600）
  // =========================================================================
  const WONDERS = {
    stone: {
      id: 'stone', era: 1, unlockTech: 'megalith_plan',
      landName: '巨石星阵', oceanName: '潮汐玄武巨碑',
      stages: [
        { stage: 1, name: '夯土奠基', oceanName: '礁盘筑基', cost: { stone: 190, lumber: 150, tools: 5, fabric: 4 }, reward: '士气上限 +4% · 石与木产 +8%' },
        { stage: 2, name: '竖立巨石柱', oceanName: '竖起玄武主碑', cost: { stone: 310, lumber: 210, masonry: 7, tools: 7, knowledge: 210 }, reward: '知识产出 +12% · 知识上限 +120' },
        { stage: 3, name: '架设星轨横梁', oceanName: '镶嵌潮汐铜环', cost: { stone: 460, masonry: 11, copper: 110, fabric: 8, tools: 9, knowledge: 340 }, reward: '全局产出 +4% · 成品转化 +6%' },
        { stage: 4, name: '铸嵌初铜圣徽 · 落成', oceanName: '点亮热泉铜核 · 落成', cost: { stone: 620, masonry: 14, copper: 165, tools: 12, knowledge: 460 }, reward: '全局产出再 +4%' }
      ]
    },
    bronze: {
      id: 'bronze', era: 2, unlockTech: 'ziggurat_blueprint',
      landName: '青铜太阳阶梯塔', oceanName: '深海青铜潮汐神殿',
      stages: [
        { stage: 1, name: '夯石台基', oceanName: '玄武潮基', cost: { stone: 1380, lumber: 960, masonry: 92, gold: 1750 }, reward: '士气上限 +4% · 砌材与石产 +8%' },
        { stage: 2, name: '三层砖阶', oceanName: '三层潮阶', cost: { stone: 1850, masonry: 145, bronze: 120, fabric: 74, gold: 2850, knowledge: 2250 }, reward: '商路 +2 条 · 全邦税收 +10%' },
        { stage: 3, name: '青铜回廊', oceanName: '深海青铜廊', cost: { stone: 2350, masonry: 195, bronze: 185, fabric: 98, gold: 4100, knowledge: 2950 }, reward: '知识 +10% · 青铜转化 +8% · 科限 +350' },
        { stage: 4, name: '镀金日轮顶殿 · 落成', oceanName: '辉光潮核圣殿 · 落成', cost: { stone: 2950, masonry: 250, bronze: 250, fabric: 132, gold: 5600, knowledge: 3500 }, reward: '全局产出 +5%' }
      ]
    },
    iron: {
      id: 'iron', era: 3, unlockTech: 'iron_wonder_blueprint',
      landName: '星仪大图书馆与钢铁灯塔', oceanName: '裂谷钢骨观测穹顶',
      stages: [
        { stage: 1, name: '水泥巨基', oceanName: '玄武水泥基盘', cost: { stone: 3400, masonry: 320, iron: 310, gold: 10500 }, reward: '全基础上限 +12% · 士气上限 +5%' },
        { stage: 2, name: '拱券书库回廊', oceanName: '深海钢肋拱架', cost: { masonry: 440, steel: 950, glass: 220, gold: 15500, knowledge: 15500 }, reward: '科学上限 +900 · 科学 +12% · 商路 +2 条' },
        { stage: 3, name: '精钢星仪穹架', oceanName: '晶镜压力穹壁', cost: { masonry: 580, steel: 1550, glass: 320, gold: 20500, knowledge: 19000 }, reward: '精钢/水泥/玻璃 +10% · 动力网格 +3 MW' },
        { stage: 4, name: '镜光旋转灯塔 · 落成', oceanName: '热泉声呐光核 · 落成', cost: { masonry: 740, steel: 2100, glass: 420, coal: 2400, gold: 25000, knowledge: 22500 }, reward: '全局产出 +6% · 灯塔光束照耀大陆' }
      ]
    }
  };

  // =========================================================================
  // 2. 连贯政体体系
  // =========================================================================
  const GOVERNMENTS = [
    { id: 'anarchy', era: 1, selectable: false, unlockTech: null, name: '部族长老共治', oceanName: '礁群长老共治' },
    { id: 'autocracy', era: 2, selectable: true, unlockTech: 'city_charter', name: '王权专制', oceanName: '礁王专制' },
    { id: 'democracy', era: 2, selectable: true, unlockTech: 'city_charter', name: '公民议事', oceanName: '潮汐议事' },
    { id: 'oligarchy', era: 2, selectable: true, unlockTech: 'city_charter', name: '商贾寡头', oceanName: '商盟寡头' },
    { id: 'theocracy', era: 2, selectable: true, unlockTech: 'city_charter', name: '神权祭司', oceanName: '潮汐祭司' },
    { id: 'empire_monarchy', era: 3, selectable: true, unlockTech: 'provincial_governor', name: '帝国君主', oceanName: '深海帝制' },
    { id: 'guild_commonwealth', era: 3, selectable: true, unlockTech: 'provincial_governor', name: '匠师公会', oceanName: '工匠商盟' },
    { id: 'republic', era: 3, selectable: true, unlockTech: 'civic_republic', name: '共和议会', oceanName: '深海共和议会' },
    { id: 'federation', era: 3, selectable: true, unlockTech: 'continental_federation', name: '大陆联邦', oceanName: '深海诸省联邦' }
  ];

  // =========================================================================
  // 3. 三大连贯周边领土（Era 2 邻邦 → Era 3 行省三路径大一统）
  // =========================================================================
  const NEIGHBORS = [
    {
      id: 'south_granary',
      era2Name: '河谷农邦', era2OceanName: '暖流藻邦',
      era3Name: '南谷粮仓省', era3OceanName: '暖流藻海省',
      milBronze: 40, milIron: 64, initRel: 58, initHstl: 40, initUnrest: 10, garrisonLock: 2,
      spyCostBronze: 110, spyCostIron: 150,
      allyCost: { gold: 420, fabric: 18 },
      raidLootBronze: { gold: 95, food: 150, copper: 40, tin: 20 },
      raidLootIron: { gold: 150, food: 220, stone: 135, iron_ore: 70 },
      tributeBronze: { gold: 0.90, food: 2.2, lumber: 1.0 },
      yieldIron: { food: 2.4, stone: 1.3, gold: 1.0 },
      annexReqMorale: 101, annexMaxHstl: 30,
      annexCost: { gold: 1500, masonry: 60 }, purchaseGold: 3400
    },
    {
      id: 'north_iron',
      era2Name: '岭南锡矿邦', era2OceanName: '海岭锡礁邦',
      era3Name: '北境铁山省', era3OceanName: '黑烟囱矿省',
      milBronze: 68, milIron: 88, initRel: 38, initHstl: 60, initUnrest: 12, garrisonLock: 2,
      spyCostBronze: 145, spyCostIron: 170,
      allyCost: { gold: 620, fabric: 26 },
      raidLootBronze: { gold: 120, copper: 70, tin: 58 },
      raidLootIron: { gold: 175, iron_ore: 135, coal: 75 },
      tributeBronze: { gold: 1.05, copper: 1.05, tin: 0.85 },
      yieldIron: { iron_ore: 1.6, coal: 0.95, gold: 1.1 },
      annexReqMorale: 104, annexMaxHstl: 26,
      annexCost: { gold: 1950, iron: 72 }, purchaseGold: 4400
    },
    {
      id: 'east_trade',
      era2Name: '海湾商埠', era2OceanName: '洋流商盟',
      era3Name: '东海商贸省', era3OceanName: '洋流总商省',
      milBronze: 54, milIron: 106, initRel: 48, initHstl: 50, initUnrest: 10, garrisonLock: 3,
      spyCostBronze: 130, spyCostIron: 195,
      allyCost: { gold: 540, fabric: 22 },
      raidLootBronze: { gold: 195, copper: 48, tin: 38 },
      raidLootIron: { gold: 280, iron_ore: 88, coal: 58 },
      tributeBronze: { gold: 1.85, copper: 0.60, tin: 0.45 },
      yieldIron: { gold: 2.6, iron_ore: 0.7, coal: 0.55 },
      annexReqMorale: 107, annexMaxHstl: 22,
      annexCost: { gold: 2500, glass: 52 }, purchaseGold: 5500
    }
  ];

  // =========================================================================
  // 4. 机械/蒸汽优先级配电网格（玩家可调优先级顺序 + 一键开关）
  // =========================================================================
  const POWER_MODULES = [
    { id: 'mines',   mw: 2, name: '矿井机械传动', oceanName: '矿井潮汐传动', effect: '金属矿与煤炭产量 +18%', oceanEffect: '裂谷矿砂与硫碳产量 +18%' },
    { id: 'cement',  mw: 2, name: '水泥机械搅炼', oceanName: '火山灰潮汐搅炼', effect: '砌材/灰浆水泥加工提速 +22%', oceanEffect: '火山灰水泥加工提速 +22%' },
    { id: 'craft',   mw: 2, name: '精密工坊传动', oceanName: '精密工室潮汐传动', effect: '工匠与炉工成品加工提速 +18%', oceanEffect: '深海工匠与炉师加工提速 +18%' },
    { id: 'academy', mw: 3, name: '学院机械星仪', oceanName: '博物院潮汐星仪', effect: '观星台通电 (+1650 科限/座) · 科学 +15%', oceanEffect: '观潮台通电 (+1650 博限/座) · 博物 +15%' }
  ];

  // =========================================================================
  // 5. Era 1 易物市集（严守反套利比值 ≤ 0.85）& 探路队
  // =========================================================================
  const BARTER_TRADES = [
    { id: 'food_to_lumber',    from: 'food',   fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'food_to_stone',     from: 'food',   fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_stone',   from: 'lumber', fromAmt: 100, to: 'stone',     toAmt: 65 },
    { id: 'lumber_to_furs',    from: 'lumber', fromAmt: 100, to: 'furs',      toAmt: 52 },
    { id: 'stone_to_lumber',   from: 'stone',  fromAmt: 100, to: 'lumber',    toAmt: 65 },
    { id: 'stone_to_copper',   from: 'stone',  fromAmt: 120, to: 'copper',    toAmt: 55 },
    { id: 'furs_to_copper',    from: 'furs',   fromAmt: 80,  to: 'copper',    toAmt: 52 },
    { id: 'food_to_knowledge', from: 'food',   fromAmt: 150, to: 'knowledge', toAmt: 45 }
  ];

  const SCOUT_MISSIONS = [
    { id: 'forage', name: '近郊寻食', oceanName: '浅礁寻贝', minSoldiers: 1, baseDuration: 24, rewards: { food: [48, 82], lumber: [26, 48] } },
    { id: 'hunt_furs', name: '远野狩猎', oceanName: '深沟围猎', minSoldiers: 2, baseDuration: 36, rewards: { food: [65, 110], furs: [28, 52], knowledge: [14, 24] } },
    { id: 'ore_survey', name: '矿崖勘探', oceanName: '热泉探矿', minSoldiers: 2, baseDuration: 45, rewards: { stone: [66, 115], knowledge: [26, 46], copper: [20, 38] } }
  ];

  // =========================================================================
  // 6. 6 组零剧透永久理念（仅当 unlockTech 已完成才出现在 UISnapshot！）
  // =========================================================================
  const DOCTRINES = [
    {
      id: 'stone_subsistence', era: 1, unlockTech: 'oral_tradition',
      title: '石器理念 ① · 生存之道', oceanTitle: '石器理念 ① · 深海生计',
      choices: [
        { id: 'nomad_hunt', name: '游猎尚武传统', oceanName: '海沟围猎传统', shortStat: '渔猎 +20% · 战力 +16% · 探路 +20%（农产 -6%）', oceanShortStat: '捕捞 +20% · 守礁 +16% · 探路 +20%（藻田 -6%）' },
        { id: 'agrarian_settle', name: '农耕定居传统', oceanName: '礁坪耕藻传统', shortStat: '农产 +18% · 人口 +16% · 仓容 +10%（军力 -6%）', oceanShortStat: '藻田 +18% · 人口 +16% · 洞容 +10%（军力 -6%）' }
      ]
    },
    {
      id: 'stone_ethos', era: 1, unlockTech: 'totem_rite',
      title: '石器理念 ② · 礼工之辩', oceanTitle: '石器理念 ② · 圣碑与礁工',
      choices: [
        { id: 'megalith_ritual', name: '巨石祭礼崇拜', oceanName: '潮汐圣碑崇拜', shortStat: '知识 +12% · 士气 +4% · 奇观 -8%（工匠 -6%）', oceanShortStat: '铭典 +12% · 士气 +4% · 奇观 -8%（工匠 -6%）' },
        { id: 'artisan_craft', name: '百工实用巧艺', oceanName: '礁坊百工巧艺', shortStat: '工匠 +18% · 造价 -4% · 采矿 +10%', oceanShortStat: '工匠 +18% · 造价 -4% · 采矿 +10%' }
      ]
    },
    {
      id: 'bronze_expansion', era: 2, unlockTech: 'city_charter',
      title: '青铜理念 ① · 拓业路线', oceanTitle: '青铜理念 ① · 礁邦拓业',
      choices: [
        { id: 'maritime_commerce', name: '海商重贸派', oceanName: '洋流重贸派', shortStat: '商路 +2 · 采购 -10% · 税收 +8%（军力 -8%）', oceanShortStat: '商路 +2 · 采购 -10% · 税收 +8%（军力 -8%）' },
        { id: 'frontier_hegemony', name: '陆疆拓土派', oceanName: '海岭拓疆派', shortStat: '军力 +18% · 采矿 +10% · 建造 -4%（采购 +6%）', oceanShortStat: '军力 +18% · 采矿 +10% · 营建 -4%（采购 +6%）' }
      ]
    },
    {
      id: 'bronze_order', era: 2, unlockTech: 'civic_theatre',
      title: '青铜理念 ② · 治世理念', oceanTitle: '青铜理念 ② · 礁邦治世',
      choices: [
        { id: 'codified_law', name: '成文法典派', oceanName: '铭石法典派', shortStat: '重税罚 -20% · 知识 +10% · 成品 +5%（士气 -2%）', oceanShortStat: '重税罚 -20% · 铭典 +10% · 成品 +5%（士气 -2%）' },
        { id: 'civic_rites', name: '礼乐教化派', oceanName: '声波礼乐派', shortStat: '士气 +5% · 上限 +4% · 奇观 -8%（税限 -5%）', oceanShortStat: '士气 +5% · 上限 +4% · 奇观 -8%（税限 -5%）' }
      ]
    },
    {
      id: 'iron_school', era: 3, unlockTech: 'blast_furnace_tech',
      title: '铁器理念 ① · 工艺学派', oceanTitle: '铁器理念 ① · 深海工艺',
      choices: [
        { id: 'heavy_machinery', name: '重工机械学派', oceanName: '深海重工涡轮派', shortStat: '铁煤 +10% · 动力 ×1.10 · 建造 -4%', oceanShortStat: '铁碳 +10% · 动力 ×1.10 · 营建 -4%' },
        { id: 'natural_optics', name: '博物光学学派', oceanName: '深海晶镜博物派', shortStat: '科学 +12% · 科限 +500 · 玻璃 +12%', oceanShortStat: '博物 +12% · 博限 +500 · 晶镜 +12%' }
      ]
    },
    {
      id: 'iron_empire', era: 3, unlockTech: 'imperial_academy',
      title: '铁器理念 ② · 疆域体制', oceanTitle: '铁器理念 ② · 深海疆域',
      choices: [
        { id: 'centralized_highways', name: '集权干道帝国', oceanName: '中央洋流集权制', shortStat: '税收 +12% · 军力 +18% · 守军 -8%', oceanShortStat: '税收 +12% · 军力 +18% · 守军 -8%' },
        { id: 'autonomous_provinces', name: '自治行省联盟', oceanName: '自治海省联盟', shortStat: '士气限 +4% · 商路 +2 · 归附并购 -10%', oceanShortStat: '士气限 +4% · 商路 +2 · 归附并购 -10%' }
      ]
    }
  ];

  // =========================================================================
  // 7. 精炼时代抉择事件（每时代 4 项，全陆海纯净双轨）
  // =========================================================================
  const DILEMMA_EVENTS = [
    {
      id: 'st_wandering_kin', era: 1, minPop: 2,
      title: '迁徙散族来投', oceanTitle: '漂流散族来投',
      desc: '一支迷途的小股同族疲惫来到聚落边缘，恳求分些口粮与落脚之地。',
      oceanDesc: '一支在暗流中离散的同族游到礁坪边缘，恳求分些藻贝与避流礁穴。',
      choices: [
        { id: 'accept', label: '接纳同族', oceanLabel: '敞开礁穴接纳', cost: { food: 28 }, effects: { addPopOrMorale: true, moraleDelta: 6, moraleSec: 60, res: { knowledge: 14 } } },
        { id: 'trade_lore', label: '赠粮换艺', oceanLabel: '赠贝换艺', cost: { food: 18 }, effects: { res: { knowledge: 20 }, fallbackRes: { lumber: 24, stone: 20 } } },
        { id: 'decline', label: '谨慎谢绝', oceanLabel: '谨慎谢绝', effects: { buffs: { prod: 45 } } }
      ]
    },
    {
      id: 'st_rich_vein', era: 1, minPop: 4,
      title: '岩壁露头矿脉', oceanTitle: '裂隙裸露矿脉',
      desc: '采石队伍在悬崖深处发现罕见的蓝绿孔雀石与规整石层。',
      oceanDesc: '采礁队伍在热泉裂隙处发现罕见的富铜析出层与致密玄武岩。',
      choices: [
        { id: 'mine_now', label: '全力抢采', oceanLabel: '全力抢采', cost: { food: 35 }, effects: { res: { stone: 55, copper: 28 }, fallbackRes: { stone: 75 } } },
        { id: 'survey', label: '测绘记事', oceanLabel: '镌刻海图', effects: { res: { knowledge: 28 }, fallbackRes: { stone: 36 } } }
      ]
    },
    {
      id: 'br_caravan', era: 2, minPop: 10,
      title: '远方商队来访', oceanTitle: '远洋商舟来访',
      desc: '一支满载异域锡矿与织锦的商队停靠河港，愿以优惠价交易。',
      oceanDesc: '一支满载海岭锡砂与发光藻锦的商舟停靠洋流港，愿以优惠价交易。',
      choices: [
        { id: 'buy_tin', label: '收购锡矿', oceanLabel: '收购锡砂', cost: { gold: 180 }, effects: { res: { tin: 85, copper: 60 } } },
        { id: 'collect_tariff', label: '征收市税', oceanLabel: '征收港税', effects: { res: { gold: 220 } } }
      ]
    },
    {
      id: 'br_scholar_debate', era: 2, minPop: 14,
      title: '城邦哲人论辩', oceanTitle: '礁邦智者共鸣',
      desc: '数位城邦书吏在广场展开历法与冶金辩论，引发全城热议。',
      oceanDesc: '数位铭典学者在礼堂展开潮汐与压铸辩论，引发全礁热议。',
      choices: [
        { id: 'patronize', label: '国库资助', oceanLabel: '司库资助', cost: { gold: 240 }, effects: { res: { knowledge: 240 }, buffs: { research: 75 } } },
        { id: 'civic_feast', label: '同乐庆典', oceanLabel: '声波盛典', cost: { food: 160 }, effects: { moraleDelta: 8, moraleSec: 90 } }
      ]
    },
    {
      id: 'ir_coke_experiment', era: 3, minPop: 24,
      title: '炉工焦炭改良试炼', oceanTitle: '炉师硫碳提纯试炼',
      desc: '一批资深炉工请求拨付煤炭与精铁开展高温脱硫炉况试验。',
      oceanDesc: '一批资深炉师请求拨付硫碳与熟铁开展高压热泉脱杂试验。',
      choices: [
        { id: 'fund_trial', label: '拨料支持试验', oceanLabel: '拨料支持试验', cost: { coal: 160, gold: 480 }, effects: { res: { knowledge: 620 }, crafts: { steel: 65 }, buffs: { furnace: 90 } } },
        { id: 'keep_steady', label: '稳产优先', oceanLabel: '稳产优先', effects: { buffs: { prod: 60 } } }
      ]
    },
    {
      id: 'ir_academy_symposium', era: 3, minPop: 28,
      title: '帝国格物大会', oceanTitle: '深海博物盛会',
      desc: '各行省学者与光学匠师齐聚王都，共议精密机械与星象测量。',
      oceanDesc: '各海省学者与晶镜匠师齐聚帝都，共议潮汐机械与深海测量。',
      choices: [
        { id: 'sponsor', label: '全额赞助学会', oceanLabel: '全额赞助博物会', cost: { gold: 850 }, effects: { res: { knowledge: 1100 }, buffs: { research: 100 } } },
        { id: 'publish', label: '刊印实用手册', oceanLabel: '铭印工坊手册', cost: { gold: 450 }, effects: { buffs: { craft: 90 }, crafts: { glass: 18 } } }
      ]
    }
  ];

  // =========================================================================
  // 8. 星火重置阶梯（1B：Era 3 末蒸汽黎明即为正式 T1 临界重置）+ CRISPR 商店
  // =========================================================================
  const PRESTIGE_TIERS = {
    T1_CRITICAL: {
      id: 'T1_CRITICAL',
      era: 3,
      unlockTech: 'dawn_of_steam',
      name: '临界星火协议',
      oceanName: '深海临界星火协议',
      desc: '铭刻本轮文明基因与知识图谱，重置世界并收割「星火余烬」与「成就专精」，用于购买永久 CRISPR 基因改造。',
      rewards: ['embers', 'mastery']
    },
    T2_BIOSEED: {
      id: 'T2_BIOSEED',
      era: 6,
      implemented: false,
      name: '生物种子方舟',
      oceanName: '深海方舟播火',
      desc: '预留：Era 6 发射方舟移民新星球 Biome，收割基因源质（Phage）并携带特质。',
      rewards: ['embers', 'phage', 'mastery', 'planetBiome']
    },
    T3_SINGULARITY: {
      id: 'T3_SINGULARITY',
      era: 7,
      implemented: false,
      name: '奇点星火跃迁',
      oceanName: '奇点深空跃迁',
      desc: '预留：Era 7 注入戴森能量跨入平行宇宙，收割奇点暗能并切换宇宙法则。',
      rewards: ['embers', 'phage', 'darkSparks', 'universe']
    }
  };

  // CRISPR 永久基因改造目录（消耗星火余烬 Embers）
  const CRISPR_UPGRADES = [
    {
      id: 'creep', name: '结构优化（Creep）', maxLevel: 5,
      costs: [40, 90, 180, 320, 520],
      descPerLevel: '全部建筑涨价指数每级 -0.01（最高 -0.05）'
    },
    {
      id: 'store', name: '空间折叠（Spatial）', maxLevel: 4,
      costs: [50, 120, 240, 420],
      descPerLevel: '按持有星火余烬比例永久扩大仓储与书库容积'
    },
    {
      id: 'crafty', name: '精密工匠（Crafty）', maxLevel: 3,
      costs: [60, 150, 300],
      descPerLevel: '1级自动工坊 2× 速；2级成品效率 1.5×；3级成品效率 2.0×'
    },
    {
      id: 'queue', name: '统筹架构（Architect）', maxLevel: 2,
      costs: [45, 130],
      descPerLevel: '1级建造队列 +2；2级建造队列容量翻倍'
    },
    {
      id: 'evolve', name: '基因记忆（Morphogenesis）', maxLevel: 4,
      costs: [35, 85, 170, 300],
      descPerLevel: '降低史前演化花费并加快早期基础积累'
    }
  ];

  // 0–4 星挑战开关（对标 Evolve 挑战星级，提高余烬与专精回报）
  const CHALLENGE_MODS = [
    { id: 'no_manual_trade', name: '自给自足', desc: '禁用手动市集/易物即时买卖（保留被动商路）' },
    { id: 'harsh_winter',    name: '严酷季候', desc: '冬季与恶劣天气惩罚 +35%' },
    { id: 'no_ember_prod',   name: '无余烬增幅', desc: '关闭星火余烬全局产率加成（仅留 CRISPR）' },
    { id: 'iron_will',       name: '钢铁意志', desc: '全建筑涨价指数 +0.02、邻邦军力 +20%' }
  ];

  const GOV_BY_ID = Object.fromEntries(GOVERNMENTS.map(g => [g.id, g]));
  const NEIGHBOR_BY_ID = Object.fromEntries(NEIGHBORS.map(n => [n.id, n]));
  const POWER_MODULE_BY_ID = Object.fromEntries(POWER_MODULES.map(m => [m.id, m]));
  const BARTER_BY_ID = Object.fromEntries(BARTER_TRADES.map(t => [t.id, t]));
  const SCOUT_BY_ID = Object.fromEntries(SCOUT_MISSIONS.map(m => [m.id, m]));
  const DOCTRINE_BY_ID = Object.fromEntries(DOCTRINES.map(d => [d.id, d]));
  const DILEMMA_BY_ID = Object.fromEntries(DILEMMA_EVENTS.map(e => [e.id, e]));
  const CRISPR_BY_ID = Object.fromEntries(CRISPR_UPGRADES.map(c => [c.id, c]));

  return {
    WONDERS,
    GOVERNMENTS,
    NEIGHBORS,
    POWER_MODULES,
    BARTER_TRADES,
    SCOUT_MISSIONS,
    DOCTRINES,
    DILEMMA_EVENTS,
    PRESTIGE_TIERS,
    CRISPR_UPGRADES,
    CHALLENGE_MODS,
    GOV_BY_ID,
    NEIGHBOR_BY_ID,
    POWER_MODULE_BY_ID,
    BARTER_BY_ID,
    SCOUT_BY_ID,
    DOCTRINE_BY_ID,
    DILEMMA_BY_ID,
    CRISPR_BY_ID
  };
});
