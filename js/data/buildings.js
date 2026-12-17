// 星火 Sim Core V3 · 38 座差异化接力建筑 + 高分化/非对称原料蠕变 + 老建筑纵向演化（降蠕变 / 换料 / 跨阈值追料 / 功能升维）
// 0 DOM / 0 WebGL / 0 外部依赖；全水栖名称零禁用词
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.buildings = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const BUILDING_CATEGORIES = [
    { id: 'housing', name: '居住与人口', oceanName: '礁居与族群' },
    { id: 'storage', name: '物理仓容池', oceanName: '浮囊与礁窖' },
    { id: 'food_eco', name: '食源与生态', oceanName: '藻田与保育' },
    { id: 'extract', name: '采掘与地层', oceanName: '矿崖与采礁' },
    { id: 'industry', name: '工艺与闭环', oceanName: '热泉工坊网' },
    { id: 'science', name: '科研与实证', oceanName: '铭典与观流' },
    { id: 'economy', name: '财税商贸与防务', oceanName: '珠贝洋运与卫防' }
  ];

  // evolutions[] 支持 4 种真实纵向演化：
  //   creepDelta   : 降低本建筑基础蠕变系数（瞬间破墙！）
  //   replaceCost  : { oldRes: { to: newRes, mult: ratio } }（换料跟着产业链迁移）
  //   addPerUnit   : { goldCap, knowledgeCap, bulkVol, power, ecoBiomass, ... }（原地功能升维）
  //   note         : 演化摘要
  // thresholdExtras: [{ fromCount, cost: { res: base }, scale }]（前易后难跨座数追料）
  const BUILDINGS = [
    // ======================== 1. 住房 4 级接力 ========================
    {
      id: 'hut', cat: 'housing', zone: 'center', era: 1, unlockTech: 'settlement',
      name: '定居窝棚', oceanName: '浅礁贝巢', plantName: '盘根树巢', fungiName: '菌网巢室',
      desc: '高蠕变初阶居所，+1 人口上限（自第 5 座起额外耗陶砖；解锁榫卯后蠕变骤降并升级骨架）',
      oceanDesc: '高蠕变初阶礁居，+1 族群上限（自第 5 座起额外耗烧结礁砖；解锁榫礁结构后蠕变骤降并稳固骨架）',
      plantDesc: '高蠕变初阶盘根居所，+1 人口上限（自第 5 座起额外耗陶砖；解锁榫卯后蠕变骤降）',
      fungiDesc: '高蠕变初阶菌网巢室，+1 人口上限（自第 5 座起额外耗陶砖；解锁榫卯后蠕变骤降）',
      baseCost: { lumber: 18, stone: 10 },
      costScale: 1.62,
      scaleMap: { lumber: 1.58, stone: 1.66 },
      thresholdExtras: [{ fromCount: 4, cost: { pottery_brick: 3 }, scale: 1.40, reqTech: 'pottery_kiln' }],
      effects: { popCap: 1 },
      evolutions: [
        { tech: 'timber_frame', creepDelta: -0.06, name: '榫卯稳固窝棚', oceanName: '榫礁稳固巢', note: '蠕变 -0.06，稳固结构' }
      ]
    },
    {
      id: 'longhouse', cat: 'housing', zone: 'center', era: 1, unlockTech: 'timber_frame',
      name: '夯土长屋', oceanName: '礁砖长巢', plantName: '连冠巨木长廊', fungiName: '多层菌丝大厅',
      desc: '中阶多户居所，+2 人口上限；解锁民户票据后每座附加金币上限',
      oceanDesc: '中阶多户礁居，+2 族群上限；解锁民户联保后每座附加珠贝上限',
      baseCost: { lumber: 55, stone: 48, pottery_brick: 6 },
      costScale: 1.42,
      scaleMap: { lumber: 1.44, stone: 1.38, pottery_brick: 1.36 },
      effects: { popCap: 2 },
      evolutions: [
        { tech: 'townhouse_plan', creepDelta: -0.05, name: '砖拱长屋', oceanName: '拱礁长巢', note: '蠕变 -0.05' },
        { tech: 'civic_notes', addEffects: { goldCap: 160 }, note: '民户票据：每座额外 +160 金币上限', oceanNote: '民户联保：每座额外 +160 珠贝上限' }
      ]
    },
    {
      id: 'townhouse', cat: 'housing', zone: 'center', era: 2, unlockTech: 'townhouse_plan',
      name: '城邦联排宅', oceanName: '城礁连廊居',
      desc: '青铜城邦接力住宅，+4 人口上限与稳定税基；铁器期解锁铁拉杆降蠕变',
      oceanDesc: '热泉青铜期接力礁居，+4 族群上限与稳定税基；深渊铁器期解锁铁筋降蠕变',
      baseCost: { pottery_brick: 16, lumber: 140, bronze: 4, gold: 120 },
      costScale: 1.34,
      scaleMap: { pottery_brick: 1.32, lumber: 1.38, bronze: 1.30, gold: 1.34 },
      effects: { popCap: 4, goldCap: 220 },
      evolutions: [
        { tech: 'civic_notes', addEffects: { goldCap: 280 }, note: '民户联保：每座额外 +280 金币上限', oceanNote: '民户联保：每座额外 +280 珠贝上限' },
        { tech: 'tenement_block', creepDelta: -0.04, replaceCost: { bronze: { to: 'iron', mult: 1.0 } }, name: '铁拉杆联排宅', oceanName: '铁筋连廊居', note: '青铜换熟铁，蠕变 -0.04', oceanNote: '青铜换精铁，蠕变 -0.04' }
      ]
    },
    {
      id: 'tenement', cat: 'housing', zone: 'center', era: 3, unlockTech: 'tenement_block',
      name: '多层工坊公寓', oceanName: '深层拱顶寓所',
      desc: '铁器高密接力住宅，+7 人口上限与大额民户金库',
      oceanDesc: '深渊高密接力寓所，+7 族群上限与大额珠贝大贝库',
      baseCost: { pottery_brick: 36, iron: 12, glass: 4, gold: 480 },
      costScale: 1.28,
      scaleMap: { pottery_brick: 1.28, iron: 1.30, glass: 1.26, gold: 1.28 },
      effects: { popCap: 7, goldCap: 650 },
      evolutions: []
    },

    // ======================== 2. 专属粮仓 + 通用仓库（m³ 全局仓容池） 4 级接力 ========================
    {
      id: 'cellar', cat: 'storage', zone: 'center', era: 1, unlockTech: 'settlement',
      name: '专属粮仓地窖', oceanName: '专属藻粮礁窖', plantName: '专属养分地窖', fungiName: '菌丝营养窖',
      desc: '专用于储藏粮食（每座固定 +260 食源上限，绝不占用通用仓库 m³）；解锁陶瓮后换陶砖降蠕变并大幅扩容',
      oceanDesc: '专用于储藏藻贝食源（每座固定 +260 食源上限，绝不占用通用仓库 m³）；解锁浮囊储运后换烧结礁砖降蠕变并大幅扩容',
      plantDesc: '专用于储藏营养基与汁液（每座固定 +260 养分上限，不占用通用仓库 m³）；解锁陶瓮后换陶砖降蠕变并扩容',
      fungiDesc: '专用于储藏腐殖菌粮（每座固定 +260 菌粮上限，不占用通用仓库 m³）；解锁陶瓮后换陶砖降蠕变并扩容',
      baseCost: { lumber: 24, stone: 20 },
      costScale: 1.62,
      scaleMap: { lumber: 1.58, stone: 1.66 },
      effects: { foodCap: 260 },
      evolutions: [
        { tech: 'amphora_storage', creepDelta: -0.06, replaceCost: { stone: { to: 'pottery_brick', mult: 0.25 } }, addEffects: { foodCap: 220 }, name: '砖衬专属粮仓', oceanName: '烧结专属藻窖', note: '石料换陶砖，蠕变 -0.06，每座额外 +220 专属食源上限', oceanNote: '礁石换烧结礁砖，蠕变 -0.06，每座额外 +220 专属食源上限' }
      ]
    },
    {
      id: 'amphora_depot', cat: 'storage', zone: 'center', era: 1, unlockTech: 'amphora_storage',
      name: '陶瓮通用仓库', oceanName: '浮囊通用货棚',
      desc: '通用物理仓库：每座向全国通用仓容池注入 +620 m³（可凭各物资滑条自由配比分配）',
      oceanDesc: '通用深海货棚：每座向全域通用仓容池注入 +620 m³（可凭各物资滑条自由配比分配）',
      baseCost: { lumber: 65, pottery_brick: 9, fabric: 4 },
      costScale: 1.38,
      scaleMap: { lumber: 1.42, pottery_brick: 1.35, fabric: 1.34 },
      effects: { bulkVol: 620 },
      evolutions: [
        { tech: 'slag_cement', creepDelta: -0.04, addEffects: { bulkVol: 340 }, name: '水泥加固通用仓', oceanName: '沉降加固通用棚', note: '蠕变 -0.04，每座额外 +340 m³' }
      ]
    },
    {
      id: 'timber_storehouse', cat: 'storage', zone: 'river', era: 2, unlockTech: 'slag_cement',
      name: '青铜架构货栈', oceanName: '洋流青铜货站',
      desc: '青铜大宗通用仓库，每座向通用仓容池注入 +1,450 m³；铁器期换铁箍降蠕变',
      oceanDesc: '高压青铜通用货站，每座向通用仓容池注入 +1,450 m³；深渊铁器期换精铁加压降蠕变',
      baseCost: { pottery_brick: 20, lumber: 160, bronze: 6, gold: 160 },
      costScale: 1.32,
      scaleMap: { pottery_brick: 1.30, lumber: 1.36, bronze: 1.32, gold: 1.30 },
      effects: { bulkVol: 1450 },
      evolutions: [
        { tech: 'iron_warehouse_tech', creepDelta: -0.04, replaceCost: { lumber: { to: 'iron', mult: 0.08 } }, addEffects: { bulkVol: 700 }, name: '铁箍加固货栈', oceanName: '精铁加压货站', note: '木材换熟铁，蠕变 -0.04，每座额外 +700 m³', oceanNote: '巨藻硬材换精铁，蠕变 -0.04，每座额外 +700 m³' }
      ]
    },
    {
      id: 'iron_warehouse', cat: 'storage', zone: 'river', era: 3, unlockTech: 'iron_warehouse_tech',
      name: '铁箍大宗货仓', oceanName: '深海压力大仓',
      desc: '低蠕变铁器通用大仓，每座向通用仓容池注入 +3,600 m³',
      oceanDesc: '低蠕变深海压力大仓，每座向通用仓容池注入 +3,600 m³',
      baseCost: { pottery_brick: 42, iron: 22, bronze: 10, gold: 520 },
      costScale: 1.24,
      scaleMap: { pottery_brick: 1.24, iron: 1.25, bronze: 1.24, gold: 1.24 },
      effects: { bulkVol: 3600 },
      evolutions: []
    },

    // ======================== 3. 食源与生态 6 座 ========================
    {
      id: 'farm', cat: 'food_eco', zone: 'farm', era: 1, unlockTech: 'farming',
      name: '河谷农田', oceanName: '潮汐藻田', plantName: '沃土肥培林', fungiName: '菌床培养基',
      desc: '基础食源与农夫效率底座；在产业网启用「灰肥轮作」可吃草木灰回肥增产',
      oceanDesc: '基础藻贝食源与采藻工效率底座；在产业网启用「矿碱藻床循环」可吃矿碱沉渣回肥增产',
      plantDesc: '为植物族群调配矿物沃土与根系养分；在产业网启用「灰肥轮作」可吃草木灰回肥增产',
      fungiDesc: '铺设腐殖质菌床培育菌粮；在产业网启用「灰肥轮作」可吃草木灰回肥增产',
      baseCost: { lumber: 24, food: 18 },
      costScale: 1.38,
      scaleMap: { lumber: 1.40, food: 1.35 },
      effects: { foodFlat: 0.65, farmerBonus: 0.12 },
      evolutions: [
        { tech: 'irrigation_canal', creepDelta: -0.04, addEffects: { foodFlat: 0.45 }, note: '灌渠联动：蠕变 -0.04，基础粮产提升', oceanNote: '导流渠联动：蠕变 -0.04，基础藻产提升' }
      ]
    },
    {
      id: 'hunting_camp', cat: 'food_eco', zone: 'farm', era: 1, unlockTech: 'hunting_craft',
      name: '围猎营地', oceanName: '深海捕捞营', plantName: '林缘防御采胶营', fungiName: '林缘腐殖采集营',
      desc: '产出食源与毛皮，肉食谱系的核心供粮建筑',
      oceanDesc: '产出藻贝食源与海兽韧皮，深海捕食谱系的核心供食设施',
      plantDesc: '巡防林缘并采集树皮纤维与高能汁液，供给族群养分与韧纤',
      fungiDesc: '搜集林缘腐殖有机质与野生兽皮，稳定补充菌粮与皮料',
      baseCost: { lumber: 38, stone: 22, tools: 2 },
      costScale: 1.44,
      scaleMap: { lumber: 1.46, stone: 1.42, tools: 1.38 },
      effects: { foodFlat: 0.72, fursFlat: 0.34 },
      evolutions: []
    },
    {
      id: 'pasture', cat: 'food_eco', zone: 'farm', era: 1, unlockTech: 'pasture_taming',
      name: '畜牧围栏', oceanName: '礁湾养殖栏', plantName: '共生传粉培育林', fungiName: '共生菌兽培育林',
      desc: '稳定产出食源与毛皮，并提升生物生态样本沉淀',
      oceanDesc: '稳定产出深海食源与海兽韧皮，并提升生物生态样本沉淀',
      plantDesc: '培育共生林兽与纤维藤蔓，稳定产出养分、韧皮并加速生物生态样本沉淀',
      fungiDesc: '培育与菌丝共生的林间动物群，产出菌粮、毛皮并提升生物生态样本沉淀',
      baseCost: { lumber: 72, food: 55, fabric: 4 },
      costScale: 1.40,
      effects: { foodFlat: 1.15, fursFlat: 0.48, bioSpecBonus: 0.008 },
      evolutions: []
    },
    {
      id: 'irrigation', cat: 'food_eco', zone: 'farm', era: 2, unlockTech: 'irrigation_canal',
      reqSurveyNode: 'fertile_river_valley',
      name: '引水灌渠', oceanName: '涌升导流渠',
      desc: '全局全部食源（农田/狩猎/牧场/腐殖/地貌）+10%/座，并持续恢复地表肥力与流域水文生态',
      oceanDesc: '全局全部藻贝食源（藻田/捕捞/养殖/海床）+10%/座，并持续恢复海藻床生物量与洋流沉降生态',
      baseCost: { stone: 95, pottery_brick: 12, tools: 6, gold: 90 },
      costScale: 1.38,
      effects: { foodMultPct: 10, ecoBiomassRegen: 0.16, ecoHydroRegen: 0.14 },
      evolutions: []
    },
    {
      id: 'forest_nursery', cat: 'food_eco', zone: 'farm', era: 2, unlockTech: 'irrigation_canal',
      reqSurveyNode: 'fertile_river_valley',
      name: '育林复育场', oceanName: '巨藻保育床',
      desc: '可持续供给木材并强力恢复地表生物量生态红线（生态流核心）',
      oceanDesc: '可持续供给巨藻硬材并强力恢复海藻床生物量红线（深海生态流核心）',
      baseCost: { lumber: 85, pottery_brick: 8, gold: 100 },
      costScale: 1.36,
      effects: { lumberFlat: 1.10, ecoBiomassRegen: 0.32, bioSpecBonus: 0.006 },
      evolutions: []
    },
    {
      id: 'watermill', cat: 'food_eco', zone: 'river', era: 2, unlockTech: 'watermill_wheel',
      name: '水车磨坊', oceanName: '洋流涡轮',
      desc: 'Era 2 放大全局食源 +12%/座；Era 3 解锁齿轮传动后青铜换熟铁、蠕变 -0.03 并原地升维兼供 +2.2 零污染机械功率！',
      oceanDesc: 'Era 2 放大全局藻贝食源 +12%/座；Era 3 解锁涡轮主轴后青铜换精铁、蠕变 -0.03 并原地升维兼供 +2.2 零污染洋流功率！',
      baseCost: { lumber: 180, pottery_brick: 16, bronze: 8, gold: 210 },
      costScale: 1.36,
      effects: { foodMultPct: 12, ecoHydroRegen: 0.08 },
      evolutions: [
        { tech: 'geared_shaft', creepDelta: -0.03, replaceCost: { bronze: { to: 'iron', mult: 1.0 } }, addEffects: { mechPower: 2.2 }, name: '水力机械轴坊', oceanName: '洋流涡轮轴坊', note: '青铜换熟铁、蠕变 -0.03，原地升维：每座额外提供 +2.2 零污染机械功率！', oceanNote: '青铜换精铁、蠕变 -0.03，原地升维：每座额外提供 +2.2 零污染洋流涡轮功率！' }
      ]
    },

    // ======================== 4. 采掘与地层 6 座 ========================
    {
      id: 'lumber_camp', cat: 'extract', zone: 'industry', era: 1, unlockTech: 'forestry_camp',
      name: '伐木林营', oceanName: '巨藻采割营', plantName: '枯枝落材收集站', fungiName: '倒木腐解营',
      desc: '高蠕变初阶木材采集（4-5 座撞陡墙，逼你研发青铜锯坊接力）',
      oceanDesc: '高蠕变初阶巨藻采割（4-5 座撞陡墙，逼你研发合金切藻坊接力）',
      plantDesc: '收集自然脱落的枯枝与硬质木栓（4-5 座撞陡墙，后续以青铜林材精切坊接力）',
      fungiDesc: '收集并分解倒木提供硬木纤维与腐殖养分（4-5 座撞陡墙，后续以锯木坊接力）',
      baseCost: { lumber: 26, stone: 16 },
      costScale: 1.74,
      scaleMap: { lumber: 1.78, stone: 1.68 },
      effects: { lumberFlat: 0.78, lumberMultPct: 10 },
      evolutions: []
    },
    {
      id: 'sawmill', cat: 'extract', zone: 'industry', era: 2, unlockTech: 'bronze_sawmill',
      name: '青铜锯木坊', oceanName: '合金切藻坊', plantName: '青铜林材精切坊',
      desc: '中阶接力木材设施，每座大幅放大全体伐木工产率 +18%',
      oceanDesc: '中阶接力巨藻设施，每座大幅放大全体巨藻采割工产率 +18%',
      plantDesc: '中阶接力枯材精切设施，每座大幅放大全体林材采收员产率 +18%',
      baseCost: { lumber: 135, pottery_brick: 12, bronze: 6, gold: 140 },
      costScale: 1.34,
      scaleMap: { lumber: 1.36, pottery_brick: 1.32, bronze: 1.34, gold: 1.32 },
      effects: { lumberFlat: 1.25, lumberMultPct: 18 },
      evolutions: [
        { tech: 'geared_shaft', addEffects: { lumberMultPct: 10 }, note: '水力齿轮提速：每座额外 +10% 伐木效率', oceanNote: '洋流涡轮提速：每座额外 +10% 采藻材效率' }
      ]
    },
    {
      id: 'quarry_pit', cat: 'extract', zone: 'quarry', era: 1, unlockTech: 'quarrying',
      name: '浅层采石坑', oceanName: '浅表玄武坑',
      desc: '高蠕变初阶采石（解锁筛分后原地析出陶土并降蠕变）',
      oceanDesc: '高蠕变初阶玄武采礁（解锁筛分后原地析出深海硅泥并降蠕变）',
      baseCost: { lumber: 28, stone: 18 },
      costScale: 1.68,
      scaleMap: { lumber: 1.72, stone: 1.64 },
      effects: { stoneFlat: 0.68, stoneMultPct: 10 },
      evolutions: [
        { tech: 'quarry_sifting', creepDelta: -0.06, addEffects: { clayFlat: 0.35 }, name: '筛分采石坑', oceanName: '筛泥玄武坑', note: '蠕变 -0.06，每座原地析出 +0.35 陶土/s', oceanNote: '蠕变 -0.06，每座原地析出 +0.35 深海硅泥/s' }
      ]
    },
    {
      id: 'stone_works', cat: 'extract', zone: 'quarry', era: 2, unlockTech: 'deep_quarry',
      name: '深层采石场', oceanName: '深崖采礁场',
      desc: '青铜接力采石设施，高产石料与陶土；铁器期演化析出高纯硅砂',
      oceanDesc: '高压青铜接力采礁设施，高产玄武礁石与深海硅泥；深渊期演化析出晶化硅砂',
      baseCost: { lumber: 120, pottery_brick: 14, bronze: 6, gold: 145 },
      costScale: 1.36,
      scaleMap: { lumber: 1.40, pottery_brick: 1.34, bronze: 1.34, gold: 1.34 },
      effects: { stoneFlat: 1.45, clayFlat: 0.62, stoneMultPct: 14 },
      evolutions: [
        { tech: 'silica_sifting', addEffects: { silicaFlat: 0.38 }, name: '硅砂分选石场', oceanName: '晶砂分选礁场', note: '原地析出高纯硅砂 +0.38/s', oceanNote: '原地析出晶化硅砂 +0.38/s' }
      ]
    },
    {
      id: 'metal_mine', cat: 'extract', zone: 'quarry', era: 1, unlockTech: 'copper_mining',
      reqSurveyNode: 'copper_vein',
      name: '铜锡矿井', oceanName: '热泉矿井',
      desc: '非对称蠕变（木材 1.48 vs 石料 1.34）；提供矿工岗并开采铜/锡，铁器期同步析出铁矿',
      oceanDesc: '非对称蠕变（巨藻材 1.48 vs 礁石 1.34）；提供热泉矿工岗并开采铜/锡，深渊期同步析出磁铁岩',
      baseCost: { lumber: 88, stone: 105, tools: 5 },
      costScale: 1.42,
      scaleMap: { lumber: 1.48, stone: 1.34, tools: 1.38 },
      effects: { minerSlots: 2, copperFlat: 0.42 },
      evolutions: [
        { tech: 'tin_prospecting', addEffects: { tinFlat: 0.24 }, note: '伴生锡砂分选：每座额外 +0.24 锡砂/s' },
        { tech: 'iron_mining', creepDelta: -0.04, addEffects: { ironOreFlat: 0.45 }, name: '深井多金属矿', oceanName: '深渊多金属热井', note: '蠕变 -0.04，每座同步采出 +0.45 铁矿/s', oceanNote: '蠕变 -0.04，每座同步采出 +0.45 磁铁岩/s' }
      ]
    },
    {
      id: 'coal_mine', cat: 'extract', zone: 'quarry', era: 3, unlockTech: 'coal_mining',
      reqSurveyNode: 'coal_basin',
      name: '深井煤矿', oceanName: '深渊硫碳井',
      desc: '提供煤矿工岗并稳定采掘煤炭供高炉与蒸汽机使用',
      oceanDesc: '提供硫碳采掘工岗并稳定采掘深渊热碳供压差熔析腔与热压涡轮机使用',
      baseCost: { lumber: 240, stone: 280, iron: 10, gold: 380 },
      costScale: 1.40,
      scaleMap: { lumber: 1.44, stone: 1.38, iron: 1.36, gold: 1.38 },
      effects: { coalMinerSlots: 2, coalFlat: 0.85 },
      evolutions: []
    },

    // ======================== 5. 工艺、冶金与生态闭环 8 座 ========================
    {
      id: 'workshop', cat: 'industry', zone: 'industry', era: 1, unlockTech: 'stone_tools',
      name: '工艺工坊', oceanName: '礁石精作坊',
      desc: '提供技师岗，按严格原料守恒生产工具、织物与陶砖',
      oceanDesc: '提供礁坊技师岗，按严格原料守恒生产精磨骨具、韧膜编织与烧结礁砖',
      baseCost: { lumber: 54, stone: 48 },
      costScale: 1.38,
      scaleMap: { lumber: 1.42, stone: 1.36 },
      effects: { artisanSlots: 2, craftEffPct: 8 },
      evolutions: [
        { tech: 'bronze_smelting', addEffects: { craftEffPct: 8 }, note: '青铜模具引入：每座额外 +8% 工艺效率' }
      ]
    },
    {
      id: 'kiln', cat: 'industry', zone: 'industry', era: 1, unlockTech: 'pottery_kiln',
      reqSurveyNode: 'clay_shoal',
      name: '焙烧窑炉', oceanName: '热泉沉积腔',
      desc: '驱动陶砖焙烧与炭焦烧制，同时副产草木灰（及焖烧木煤焦油）融入产业网',
      oceanDesc: '依托热泉压差驱动礁砖烧结与硫碳富集，同时副产矿碱沉渣（及深海沥青胶）融入产业网',
      baseCost: { stone: 75, clay: 35, lumber: 50 },
      costScale: 1.42,
      effects: { kilnCap: 1, artisanSlots: 1 },
      evolutions: [
        { tech: 'retort_kiln', creepDelta: -0.04, name: '焖烧闭环窑', oceanName: '闭环压差沉积腔', note: '蠕变 -0.04，大幅省木并回收焦油', oceanNote: '蠕变 -0.04，大幅省藻材并回收深海沥青胶' }
      ]
    },
    {
      id: 'bronze_smelter', cat: 'industry', zone: 'industry', era: 2, unlockTech: 'bronze_smelting',
      reqSurveyNode: 'tin_placer',
      name: '青铜坩埚炉', oceanName: '高压青铜舱',
      desc: '提供冶金炉工岗，合铸青铜并副产冶炼矿渣（下游矿渣路基/水泥可吃废成金！）',
      oceanDesc: '提供压差舱技师岗，合铸高压青铜并副产压差矿渣（下游填礁/沉降礁泥可吃废成金！）',
      baseCost: { stone: 170, pottery_brick: 14, copper: 85, tools: 8 },
      costScale: 1.40,
      scaleMap: { stone: 1.42, pottery_brick: 1.38, copper: 1.38, tools: 1.36 },
      effects: { smelterSlots: 2, bronzeCap: 1 },
      evolutions: [
        { tech: 'slag_cement', creepDelta: -0.04, note: '炉衬升级：蠕变 -0.04', oceanNote: '耐压舱衬升级：蠕变 -0.04' }
      ]
    },
    {
      id: 'luxury_atelier', cat: 'industry', zone: 'center', era: 2, unlockTech: 'atelier_guild',
      name: '精工消费品作坊', oceanName: '珠晶精工坊',
      desc: '消耗织物/毛皮/陶土生产高溢价精工消费品，直接拉升商贾市民满意与现金流',
      oceanDesc: '消耗韧膜/海兽皮/硅泥生产高溢价珠晶工艺品，直接拉升洋商市民满意与珠贝流',
      baseCost: { pottery_brick: 16, fabric: 10, bronze: 8, gold: 220 },
      costScale: 1.38,
      effects: { artisanSlots: 1, atelierCap: 1, goldFlat: 1.8 },
      evolutions: []
    },
    {
      id: 'blast_furnace', cat: 'industry', zone: 'industry', era: 3, unlockTech: 'iron_smelting',
      reqSurveyNode: 'magnetite_seam',
      name: '鼓风高炉', oceanName: '熔岩压差熔析腔',
      desc: '铁器冶金核心，消耗燃料与铁矿高效炼成熟铁与高碳精钢，副产大量矿渣',
      oceanDesc: '深渊热泉熔析核心，消耗硫碳/热碳与磁铁岩高效合成精铁与超压精钢，副产压差矿渣',
      baseCost: { pottery_brick: 32, bronze: 14, iron_ore: 120, gold: 420 },
      costScale: 1.36,
      scaleMap: { pottery_brick: 1.34, bronze: 1.36, iron_ore: 1.38, gold: 1.36 },
      effects: { smelterSlots: 2, furnaceCap: 1 },
      evolutions: []
    },
    {
      id: 'glass_works', cat: 'industry', zone: 'industry', era: 3, unlockTech: 'optical_glass',
      reqSurveyNode: 'quartz_ridge',
      name: '光学玻璃窑', oceanName: '晶镜生物矿化腔',
      desc: '闭环消耗高纯硅砂 + 草木灰 + 燃料熔铸光学玻璃，供给观象台与印刷坊',
      oceanDesc: '闭环消耗晶化硅砂 + 矿碱沉渣 + 热碳矿化合成深海晶镜，供给观测塔与声光晶纹刻藏局',
      baseCost: { pottery_brick: 28, iron: 12, silica: 75, gold: 480 },
      costScale: 1.38,
      effects: { artisanSlots: 1, glassCap: 1 },
      evolutions: []
    },
    {
      id: 'steam_engine', cat: 'industry', zone: 'industry', era: 3, unlockTech: 'steam_power',
      name: '煤炭蒸汽机', oceanName: '深海热压涡轮机',
      desc: '严格按煤炭供给比例输出最高 +7.5 爆发机械功率，并令鼓风高炉与活字印刷坊产速最高 +18%/座（推高大气负载）',
      oceanDesc: '严格按深渊热碳供给比例输出最高 +7.5 爆发涡轮功率，并令熔析腔与刻藏局产速最高 +18%/座（推高水体热负荷）',
      baseCost: { iron: 22, steel: 14, pottery_brick: 36, gold: 780 },
      costScale: 1.42,
      effects: { mechPower: 7.5, smeltPrintBoostPct: 18, coalBurn: 0.75, ecoAtmoDrain: 0.50 },
      evolutions: []
    },
    {
      id: 'scrubber_basin', cat: 'industry', zone: 'river', era: 3, unlockTech: 'scrubber_ecology',
      name: '沉淀洗涤生态站', oceanName: '深海沉降净化站',
      desc: '主动回收矿渣与焦油、净化流域水文与大气清晰度，直接推升产业网完整度！',
      oceanDesc: '主动回收压差矿渣与沥青胶、净化洋流沉降与水体溶氧，直接推升产业网完整度！',
      baseCost: { pottery_brick: 30, iron: 14, glass: 4, gold: 560 },
      costScale: 1.34,
      effects: { ecoHydroRegen: 0.45, ecoAtmoRegen: 0.45, wasteScrub: 0.60 },
      evolutions: []
    },

    // ======================== 6. 知识科研 5 类互补接力建筑（彻底解决 #4） ========================
    {
      id: 'hearth_circle', cat: 'science', zone: 'center', era: 1, unlockTech: 'oral_tradition',
      name: '口述学社', oceanName: '声波传学坛', plantName: '化学素年轮铭社', fungiName: '菌丝电讯社',
      desc: '高蠕变初阶科研建筑（4 座即撞墙），提供基础学者岗与知识上限',
      oceanDesc: '高蠕变初阶铭典设施（4 座即撞墙），提供基础铭典学者岗与铭典上限',
      plantDesc: '以挥发化学素与年轮刻痕记录部族知识（4 座即撞墙），提供基础学者岗与知识上限',
      fungiDesc: '借地下菌丝电化学脉冲传递记忆（4 座即撞墙），提供基础学者岗与知识上限',
      baseCost: { lumber: 36, stone: 32 },
      costScale: 1.66,
      scaleMap: { lumber: 1.64, stone: 1.68 },
      effects: { scholarSlots: 1, knowledgeCap: 85, knowFlat: 0.25 },
      evolutions: [
        { tech: 'clay_archive', creepDelta: -0.06, addEffects: { knowledgeCap: 45 }, note: '泥板记录：蠕变 -0.06，每座 +45 知识上限', oceanNote: '刻礁铭录：蠕变 -0.06，每座 +45 铭典上限' }
      ]
    },
    {
      id: 'archive', cat: 'science', zone: 'center', era: 1, unlockTech: 'clay_archive',
      name: '典籍档案馆', oceanName: '刻礁铭典馆',
      desc: '低蠕变扩容支柱（1.24）：大幅提升知识上限，每座放大全体学者产速 +6% 并承接实证入馆',
      oceanDesc: '低蠕变扩容支柱（1.24）：大幅提升铭典上限，每座放大全体铭典学者产速 +6% 并承接实证入馆',
      baseCost: { pottery_brick: 8, fabric: 5, lumber: 75 },
      costScale: 1.24,
      scaleMap: { pottery_brick: 1.24, fabric: 1.25, lumber: 1.24 },
      effects: { knowledgeCap: 220, scholarAmpPct: 6 },
      evolutions: [
        { tech: 'city_academy', addEffects: { knowledgeCap: 160 }, note: '分类编目：每座额外 +160 知识上限', oceanNote: '分类编目：每座额外 +160 铭典上限' },
        { tech: 'movable_print', replaceCost: { fabric: { to: 'glass', mult: 0.35 } }, addEffects: { knowledgeCap: 420 }, note: '印本典藏：织物换光学玻璃，每座额外 +420 知识上限', oceanNote: '晶纹刻藏：韧膜换深海晶镜，每座额外 +420 铭典上限' }
      ]
    },
    {
      id: 'academy', cat: 'science', zone: 'academy', era: 2, unlockTech: 'city_academy',
      name: '城邦书院', oceanName: '城礁学院',
      desc: '青铜接力核心科研院，提供 2 名学者岗、大额知识上限与学科研究加速',
      oceanDesc: '高压青铜接力核心科研院，提供 2 名铭典学者岗、大额铭典上限与学科研究加速',
      baseCost: { pottery_brick: 22, bronze: 8, fabric: 8, gold: 240 },
      costScale: 1.42,
      scaleMap: { pottery_brick: 1.40, bronze: 1.42, fabric: 1.38, gold: 1.46 },
      effects: { scholarSlots: 2, knowledgeCap: 680, knowFlat: 0.85 },
      evolutions: []
    },
    {
      id: 'observatory', cat: 'science', zone: 'academy', era: 2, unlockTech: 'bronze_astronomy',
      reqSurveyNode: 'fossil_bed',
      name: '天象观象台', oceanName: '深海潮汐观测塔',
      desc: '直吃「大气清晰度绿区红利」！晴朗低烟尘时爆发高额知识并周期产出工程实证样本',
      oceanDesc: '直吃「水体溶氧与热平衡绿区红利」！清流稳态时爆发高额铭典知识并周期产出工程实证样本',
      baseCost: { pottery_brick: 26, bronze: 12, stone: 220, gold: 380 },
      costScale: 1.38,
      effects: { scholarSlots: 1, knowledgeCap: 920, astroKnow: 1.35, engSpecBonus: 0.015 },
      evolutions: [
        { tech: 'precision_optics', replaceCost: { bronze: { to: 'glass', mult: 0.6 } }, addEffects: { knowledgeCap: 1200, astroKnow: 1.65, engSpecBonus: 0.015 }, name: '光学精密天文台', oceanName: '晶镜深海观测塔', note: '青铜换光学玻璃，每座额外 +1,200 知识上限，天文产出 ×2.22、工程样本翻倍！', oceanNote: '青铜换深海晶镜，每座额外 +1,200 铭典上限，观测产出 ×2.22、工程样本翻倍！' }
      ]
    },
    {
      id: 'printing_hall', cat: 'science', zone: 'academy', era: 3, unlockTech: 'movable_print',
      name: '机械活字印刷坊', oceanName: '声光晶纹刻藏局',
      desc: '消耗木材并同时借力水力轴与蒸汽机机械功率，按「学者人数 × 印刷坊数」产生乘法级知识爆发与巨额上限',
      oceanDesc: '消耗巨藻硬材并同时借力洋流涡轮与深海热压功率，按「铭典学者 × 刻藏局数」产生乘法级知识爆发与巨额上限',
      baseCost: { iron: 16, steel: 8, glass: 6, lumber: 320, gold: 720 },
      costScale: 1.34,
      effects: { knowledgeCap: 2100, printScholarSynergy: 0.045, lumberBurn: 0.65 },
      evolutions: []
    },

    // ======================== 7. 金币财税、商贸文旅与防务 5 类互补建筑（彻底解决 #4） ========================
    {
      id: 'barter_post', cat: 'economy', zone: 'river', era: 1, unlockTech: 'barter_law',
      name: '易物商栈', oceanName: '浅礁易物栈',
      desc: '高蠕变初阶商贸建筑，解锁市场变现、基础金币上限、早期汇率加成与商帮契约',
      oceanDesc: '高蠕变初阶易物设施，解锁市场变现、基础珠贝上限、早期汇率加成与商帮契约',
      baseCost: { lumber: 68, stone: 54, fabric: 4 },
      costScale: 1.60,
      scaleMap: { lumber: 1.62, stone: 1.58, fabric: 1.55 },
      effects: { goldCap: 450, goldFlat: 0.55, tradeRatePct: 2 },
      evolutions: [
        { tech: 'coinage_bank', creepDelta: -0.05, addEffects: { goldCap: 300 }, note: '标准钱币：蠕变 -0.05，每座 +300 金币上限', oceanNote: '标准珠贝：蠕变 -0.05，每座 +300 珠贝上限' }
      ]
    },
    {
      id: 'treasury_bank', cat: 'economy', zone: 'center', era: 2, unlockTech: 'coinage_bank',
      name: '铸币票号', oceanName: '珠贝宝库',
      desc: '提供司账岗按比例放大全局税收，并大幅扩容国库金币上限',
      oceanDesc: '提供珠贝司账岗按比例放大全局税收，并大幅扩容城礁珠贝上限',
      baseCost: { pottery_brick: 18, bronze: 8, gold: 180 },
      costScale: 1.40,
      scaleMap: { pottery_brick: 1.38, bronze: 1.40, gold: 1.44 },
      effects: { bankerSlots: 2, goldCap: 1600 },
      evolutions: [
        { tech: 'iron_warehouse_tech', replaceCost: { bronze: { to: 'iron', mult: 1.4 } }, addEffects: { goldCap: 2200 }, name: '精铁金库票号', oceanName: '精铁加压宝库', note: '青铜换熟铁，每座额外 +2,200 金币上限', oceanNote: '青铜换精铁，每座额外 +2,200 珠贝上限' }
      ]
    },
    {
      id: 'harbor_wharf', cat: 'economy', zone: 'river', era: 2, unlockTech: 'river_port',
      name: '河海货港', oceanName: '深海洋流枢纽港',
      desc: '提供掌柜岗、扩充通用物理仓容与商帮订单容量、改善市场买卖汇率；启用焦油防腐闭环享额外运力与物理仓容',
      oceanDesc: '提供洋流商官岗、扩充通用仓容与商帮订单容量、改善市场汇率；启用沥青封舱闭环享额外运力与仓容',
      baseCost: { lumber: 190, pottery_brick: 16, bronze: 10, gold: 240 },
      costScale: 1.36,
      effects: { merchantSlots: 2, corridorSlots: 1, tradeRatePct: 4, bulkVol: 320, goldCap: 750 },
      evolutions: []
    },
    {
      id: 'amphitheatre', cat: 'economy', zone: 'center', era: 2, unlockTech: 'civic_theatre',
      name: '城邦剧场与广场', oceanName: '回声共鸣广场',
      desc: '抬高士气上限与市民满意度，并按已建成的奇观/分期丰碑总阶数持续征收商旅文旅税！',
      oceanDesc: '抬高士气上限与市民满意度，并按已建成的巨构/浮雕碑总阶数持续征收洋旅税！',
      baseCost: { stone: 180, pottery_brick: 18, fabric: 10, gold: 260 },
      costScale: 1.46,
      effects: { moraleBonus: 5, moraleCapBonus: 4, tourismGoldBase: 1.2, goldCap: 500 },
      evolutions: []
    },
    {
      id: 'garrison', cat: 'economy', zone: 'center', era: 1, unlockTech: 'garrison_drill',
      name: '城邦营垒', oceanName: '礁壁卫垒',
      desc: '提供城邦卫士编制，支持城邦防务威慑、护航商路与可控风险战术快掠',
      oceanDesc: '提供深海礁卫编制，支持城礁防务威慑、护航洋流商路与可控风险战术快掠',
      baseCost: { lumber: 72, stone: 68, tools: 4 },
      costScale: 1.44,
      scaleMap: { lumber: 1.46, stone: 1.42, tools: 1.40 },
      effects: { soldierSlots: 3, defenseFlat: 6 },
      evolutions: [
        { tech: 'iron_smelting', addEffects: { defenseFlat: 8 }, note: '铁甲武装：每座额外 +8 防务战力', oceanNote: '精铁武装：每座额外 +8 礁卫防务战力' }
      ]
    }
  ];

  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const BUILDING_CAT_BY_ID = Object.fromEntries(BUILDING_CATEGORIES.map(c => [c.id, c]));

  function getBuildingEvolutionInfo(bld, techs, isAquatic) {
    const t = techs || {};
    let creepDelta = 0;
    let evoLevel = 0;
    let activeName = null;
    let activeOceanName = null;
    const costReplacements = {};
    const extraEffects = {};
    const notes = [];

    if (bld.evolutions) {
      for (const ev of bld.evolutions) {
        if (!t[ev.tech]) continue;
        evoLevel++;
        if (ev.creepDelta) creepDelta += ev.creepDelta;
        if (ev.name) activeName = ev.name;
        if (ev.oceanName) activeOceanName = ev.oceanName;
        if (ev.replaceCost) {
          for (const [oldRes, spec] of Object.entries(ev.replaceCost)) {
            costReplacements[oldRes] = spec;
          }
        }
        if (ev.addEffects) {
          for (const [k, v] of Object.entries(ev.addEffects)) {
            extraEffects[k] = (extraEffects[k] || 0) + v;
          }
        }
        const nTxt = (isAquatic && ev.oceanNote) ? ev.oceanNote : ev.note;
        if (nTxt) notes.push(nTxt);
      }
    }

    return { evoLevel, creepDelta, activeName, activeOceanName, costReplacements, extraEffects, notes };
  }

  function getBuildingName(id, techs, isAquatic, cladeRuleId) {
    const b = BUILDING_BY_ID[id];
    if (!b) return id;
    const ev = getBuildingEvolutionInfo(b, techs, isAquatic);
    if (isAquatic) return ev.activeOceanName || b.oceanName || b.name;
    if (ev.activeName) return ev.activeName;
    if (cladeRuleId === 'plant_photosyn' && b.plantName) return b.plantName;
    if (cladeRuleId === 'fungi_compost' && b.fungiName) return b.fungiName;
    return b.name;
  }

  function getBuildingDesc(id, isAquatic, cladeRuleId) {
    const b = BUILDING_BY_ID[id];
    if (!b) return '';
    if (isAquatic && b.oceanDesc) return b.oceanDesc;
    if (!isAquatic && cladeRuleId === 'plant_photosyn' && b.plantDesc) return b.plantDesc;
    if (!isAquatic && cladeRuleId === 'fungi_compost' && b.fungiDesc) return b.fungiDesc;
    return b.desc || '';
  }

  return {
    BUILDING_CATEGORIES,
    BUILDINGS,
    BUILDING_BY_ID,
    BUILDING_CAT_BY_ID,
    getBuildingEvolutionInfo,
    getBuildingName,
    getBuildingDesc
  };
});
