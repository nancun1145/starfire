// 星火 Sim Core V3 · 65 项零水分高实感科技树（Era 1: 21 / Era 2: 23 / Era 3: 21）
// 每项科技均标注硬科幻领域 domain (geo/bio/eng/soc) 对接实证样本破壁，且每项都带来真实建筑接力、老建筑纵向演化或机制跃迁
// 0 DOM / 0 WebGL / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.techs = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const TECHS = [
    // ======================= ERA 1: 石器时代 (21 项) =======================
    {
      id: 'stone_tools', era: 1, domain: 'geo', prereqs: [],
      name: '打制石骨工具', oceanName: '精磨骨贝具', plantName: '硬木与石器工具',
      cost: { lumber: 10, stone: 8 },
      eff: '解锁工具精制、工艺工坊、技师与采石工岗位，开启「① 地形探索与勘探」并直探「燧石露头」，手采 +35%',
      oceanEff: '解锁骨具精制、礁石精作坊、礁坊技师与玄武采掘工岗位，开启「① 海床探索与勘探」并直探「黑曜岩脊」，手采 +35%'
    },
    {
      id: 'settlement', era: 1, domain: 'eng', prereqs: ['stone_tools'],
      name: '定居窝棚与地窖', oceanName: '浅礁贝巢与储窖', plantName: '盘根树巢与养分窖', fungiName: '菌网巢室与养分窖',
      cost: { lumber: 18, stone: 12 },
      eff: '解锁定居窝棚(+1口)、专属粮仓地窖与「通用仓库池 (m³)」自由滑条',
      oceanEff: '解锁浅礁贝巢(+1口)、专属藻粮礁窖与「通用仓容池 (m³)」自由滑条'
    },
    {
      id: 'oral_tradition', era: 1, domain: 'soc', prereqs: ['settlement'],
      name: '口述传承与刻符', oceanName: '声波传学与刻礁', plantName: '化学素与年轮刻录', fungiName: '菌丝电讯传承',
      cost: { food: 18, lumber: 16 },
      eff: '解锁知识资源、口述学社与学者岗位，开启系统性研究',
      oceanEff: '解锁铭典知识、声波传学坛与铭典学者岗位，开启系统性研究'
    },
    {
      id: 'hunting_craft', era: 1, domain: 'bio', prereqs: ['settlement', 'oral_tradition'],
      name: '围猎与皮草工艺', oceanName: '深海捕捞与皮质', plantName: '林域御兽与韧皮采收', fungiName: '林下捕猎与几丁鞣制',
      cost: { knowledge: 12, lumber: 20, tools: 1 },
      eff: '解锁毛皮资源与围猎营地，拓展食源与革具原料',
      oceanEff: '解锁海兽韧皮与深海捕捞营，拓展藻贝食源与韧膜原料',
      plantEff: '解锁树皮纤维与林缘采胶营，拓展养分与纤维原料'
    },
    {
      id: 'farming', era: 1, domain: 'bio', prereqs: ['settlement', 'oral_tradition'],
      name: '定居农耕栽培', oceanName: '潮汐藻田栽培', plantName: '沃土肥培与根网育林', fungiName: '河谷菌床培养基',
      cost: { knowledge: 16, food: 22, lumber: 18 },
      eff: '解锁河谷农田，近郊可直探「沃土河谷盆地」（探明解锁灌渠与育林复育场）',
      oceanEff: '解锁潮汐藻田，近海可直探「暖流肥沃海盆」（探明解锁导流渠与巨藻保育床）'
    },
    {
      id: 'quarrying', era: 1, domain: 'geo', prereqs: ['stone_tools', 'oral_tradition'],
      name: '露头采石与黏土勘探', oceanName: '玄武采掘与硅泥勘探',
      cost: { knowledge: 20, lumber: 24, tools: 2 },
      eff: '解锁浅层采石坑、实证样本沉淀、近郊直探「黏土滩」（解锁焙烧窑炉）与燧石露头 Lv.2 精采减污',
      oceanEff: '解锁浅表玄武坑、实证样本沉淀、近海直探「硅泥冲积盆」（解锁热泉沉积腔）与黑曜岩脊 Lv.2 精采减污'
    },
    {
      id: 'forestry_camp', era: 1, domain: 'bio', prereqs: ['quarrying'],
      name: '伐木林营体系', oceanName: '巨藻采割营体系', plantName: '枯枝落材收集体系', fungiName: '倒木腐解营体系',
      cost: { knowledge: 26, lumber: 32, tools: 2 },
      eff: '解锁伐木林营，早期木材产率显著提升',
      oceanEff: '解锁巨藻采割营，早期巨藻硬材产率显著提升',
      plantEff: '解锁落枝收集站，可持续回收枯枝落材显著提升硬材产率'
    },
    {
      id: 'weaving_craft', era: 1, domain: 'eng', prereqs: ['hunting_craft', 'oral_tradition'],
      name: '编织与革具工坊', oceanName: '韧膜编织工艺', plantName: '韧皮纤维编织工艺',
      cost: { knowledge: 34, furs: 18, lumber: 28 },
      eff: '解锁织物革具精制，用于货棚、档案馆与商栈建设',
      oceanEff: '解锁韧膜编织精制，用于浮囊货棚、铭典馆与易物栈建设'
    },
    {
      id: 'pottery_kiln', era: 1, domain: 'geo', prereqs: ['quarrying'],
      name: '陶土烧制与灰肥闭环', oceanName: '硅泥压铸与矿碱闭环',
      cost: { knowledge: 48, stone: 48, lumber: 38 },
      eff: '解锁陶土、草木灰、陶砖建材与焙烧窑炉，正式激活「产业网与三域生态」！',
      oceanEff: '解锁深海硅泥、矿碱沉渣、烧结礁砖与热泉沉积腔，正式激活「产业网与三域生态」！'
    },
    {
      id: 'tribal_customs', era: 1, domain: 'soc', prereqs: ['settlement', 'oral_tradition'],
      name: '部族惯例法典', oceanName: '浅礁共治惯例',
      cost: { knowledge: 62, lumber: 45, stone: 32 },
      eff: '解锁第 1 个可重组「法典槽」与初阶法典（公社均粮 / 行会学徒），无需先种田即可开启制度建设！',
      oceanEff: '解锁第 1 个可重组「法典槽」与初阶法典（公社均藻 / 行会学徒），开启浅礁共治制度！'
    },
    {
      id: 'timber_frame', era: 1, domain: 'eng', prereqs: ['forestry_camp', 'pottery_kiln'],
      name: '榫卯木构承重', oceanName: '榫礁承重结构',
      cost: { knowledge: 80, lumber: 75, pottery_brick: 6 },
      eff: '老建筑演化：窝棚蠕变 -0.06；解锁接力住宅「夯土长屋(+2口)」',
      oceanEff: '老设施演化：浅礁贝巢蠕变 -0.06；解锁接力礁居「礁砖长巢(+2口)」'
    },
    {
      id: 'amphora_storage', era: 1, domain: 'eng', prereqs: ['pottery_kiln', 'weaving_craft'],
      name: '陶瓮标准化储运', oceanName: '浮囊标准化储运',
      cost: { knowledge: 96, pottery_brick: 8, fabric: 4 },
      eff: '老建筑演化：专属粮仓地窖换陶砖且降蠕变 -0.06；解锁通用「陶瓮货棚(+620 m³)」',
      oceanEff: '老设施演化：专属藻粮礁窖换烧结礁砖且降蠕变 -0.06；解锁通用「浮囊货棚(+620 m³)」'
    },
    {
      id: 'pasture_taming', era: 1, domain: 'bio', prereqs: ['hunting_craft', 'weaving_craft'],
      name: '畜牧驯化围栏', oceanName: '礁湾养殖围栏', plantName: '共生菌兽培育林', fungiName: '共生节肢养殖床',
      cost: { knowledge: 112, food: 70, fabric: 5 },
      eff: '解锁畜牧围栏，双产食源与毛皮并持续沉淀生物生态样本',
      oceanEff: '解锁礁湾养殖栏，双产藻贝食源与海兽韧皮并持续沉淀生物生态样本'
    },
    {
      id: 'clay_archive', era: 1, domain: 'soc', prereqs: ['pottery_kiln', 'tribal_customs', 'weaving_craft'],
      name: '泥板刻录档案馆', oceanName: '刻礁铭典档案馆',
      cost: { knowledge: 132, pottery_brick: 10, fabric: 5 },
      eff: '老建筑演化：口述学社降蠕变；解锁低蠕变「典籍档案馆」与实证样本永久入馆（上限 40 份）！',
      oceanEff: '老设施演化：声波传学坛降蠕变；解锁低蠕变「刻礁铭典馆」与实证样本永久入馆（上限 40 份）！'
    },
    {
      id: 'barter_law', era: 1, domain: 'soc', prereqs: ['amphora_storage', 'tribal_customs'],
      name: '河谷易物与计量', oceanName: '礁湾易物与计量',
      cost: { knowledge: 158, pottery_brick: 10, fabric: 6 },
      eff: '解锁金币、易物商栈、实时波动市场与早期商帮契约！',
      oceanEff: '解锁标准珠贝、浅礁易物栈、实时波动市场与早期商帮契约！'
    },
    {
      id: 'garrison_drill', era: 1, domain: 'soc', prereqs: ['tribal_customs', 'weaving_craft'],
      name: '部族营垒防务', oceanName: '礁壁卫垒防务',
      cost: { knowledge: 185, lumber: 85, tools: 6 },
      eff: '解锁城邦营垒、卫士岗位与公民征募法典，提升防务与快掠战力',
      oceanEff: '解锁礁壁卫垒、深海礁卫岗位与族民征募法典，提升防务与快掠战力'
    },
    {
      id: 'copper_mining', era: 1, domain: 'geo', prereqs: ['quarrying', 'timber_frame'],
      name: '红铜露头开采', oceanName: '热泉铜矿开采',
      cost: { knowledge: 220, stone: 110, tools: 8 },
      eff: '解锁铜矿、铜锡矿井与矿工岗，解锁浅层铜脉远郊勘探',
      oceanEff: '解锁热泉铜矿、热泉矿井与热泉矿工岗，解锁黑烟囱红铜喷口深海勘探'
    },
    {
      id: 'quarry_sifting', era: 1, domain: 'geo', prereqs: ['copper_mining', 'pottery_kiln'],
      name: '采石筛分陶土', oceanName: '玄武筛分硅泥',
      cost: { knowledge: 265, stone: 130, pottery_brick: 12 },
      eff: '老建筑演化：浅层采石坑降蠕变 -0.06 并原地副产陶土！',
      oceanEff: '老设施演化：浅表玄武坑降蠕变 -0.06 并原地副产深海硅泥！'
    },
    {
      id: 'stone_wonder_plan', era: 1, domain: 'eng', prereqs: ['clay_archive', 'quarry_sifting'],
      name: '巨石观象奇观规划', oceanName: '玄武潮汐碑规划',
      cost: { knowledge: 315, stone: 160, pottery_brick: 14 },
      eff: '解锁石器分期奇观「巨石观象奇观」（支持 1%/10%/25% 分期投入）',
      oceanEff: '解锁石器浅礁分期巨构「玄武潮汐圣碑」（支持 1%/10%/25% 分期投入）'
    },
    {
      id: 'charcoal_kiln', era: 1, domain: 'geo', prereqs: ['copper_mining', 'pottery_kiln'],
      name: '高温炭化窑术', oceanName: '高温硫碳浓缩术',
      cost: { knowledge: 375, lumber: 180, pottery_brick: 16 },
      eff: '解锁炭焦燃料与产业网「炭化与炼焦」工艺槽，奠定金属冶炼高温基础',
      oceanEff: '解锁浓缩硫碳与产业网「硫碳浓缩」工艺槽，奠定热泉压差熔析基础'
    },
    {
      id: 'bronze_dawn', era: 1, domain: 'eng', prereqs: ['charcoal_kiln', 'barter_law', 'clay_archive'],
      name: '青铜时代破晓', oceanName: '热泉青铜破晓',
      cost: { knowledge: 460, copper: 90, charcoal: 55, pottery_brick: 18 },
      eff: '迈入 Era 2 青铜时代！全面开启合金冶炼、城邦阶级体制与跨流域商帮博弈',
      oceanEff: '迈入 Era 2 热泉青铜期！全面开启高压合铸、城礁阶级体制与跨洋流商帮博弈',
      advancesEra: 2
    },

    // ======================= ERA 2: 青铜时代 (23 项) =======================
    {
      id: 'tin_prospecting', era: 2, domain: 'geo', prereqs: ['bronze_dawn'],
      name: '古河锡砂勘探', oceanName: '重砂洋扇勘探',
      cost: { knowledge: 580, copper: 110, gold: 120 },
      eff: '解锁锡砂、中层地貌深探（发现锡砂扇与化石层），矿井演化伴生锡砂！',
      oceanEff: '解锁沉降锡砂、中层海床深探（发现重砂沉积扇与贝壳沉积层），热泉矿井演化伴生锡砂！'
    },
    {
      id: 'bronze_smelting', era: 2, domain: 'geo', prereqs: ['tin_prospecting'],
      name: '双釜青铜合铸', oceanName: '高压青铜电沉积',
      cost: { knowledge: 700, copper: 140, tin: 65, charcoal: 80 },
      eff: '解锁青铜锭、冶炼矿渣、青铜坩埚炉、炉工岗、产业网「冶金槽」与早期矿渣路基消纳路线',
      oceanEff: '解锁高压青铜、压差矿渣、高压青铜舱、压差舱技师岗、产业网「热泉压差冶金槽」与早期矿渣填礁路线'
    },
    {
      id: 'civic_classes', era: 2, domain: 'soc', prereqs: ['bronze_dawn'],
      name: '城邦体制与阶级分化', oceanName: '城礁体制与阶级分化',
      cost: { knowledge: 800, pottery_brick: 24, gold: 220 },
      eff: '解锁 5 大根本体制底座、4 大社会阶级（话语权×满意度）、法典槽上限 +1 与紧急法令！'
    },
    {
      id: 'coinage_bank', era: 2, domain: 'soc', prereqs: ['civic_classes', 'bronze_smelting'],
      name: '铸币与国库票号', oceanName: '标准珠贝宝库',
      cost: { knowledge: 940, bronze: 14, gold: 280 },
      eff: '解锁铸币票号、司账岗、统一度量衡法典与大赦庆典，老易物栈降蠕变！',
      oceanEff: '解锁珠贝宝库、珠贝司账岗、统一度量衡法典与庆典补贴，老易物栈降蠕变！'
    },
    {
      id: 'river_port', era: 2, domain: 'soc', prereqs: ['coinage_bank'],
      name: '河海货港与商帮外交', oceanName: '深海洋流货港与商帮',
      cost: { knowledge: 1120, lumber: 280, bronze: 18, gold: 360 },
      eff: '解锁河海货港、掌柜岗、3 大周边城邦商帮大订单、驻外实体设施建设与战术快掠！',
      oceanEff: '解锁洋流枢纽港、洋流商官岗、3 大周边城礁商帮大订单、驻外实体设施建设与战术快掠！'
    },
    {
      id: 'bronze_sawmill', era: 2, domain: 'eng', prereqs: ['bronze_smelting'],
      name: '青铜锯木工坊', oceanName: '合金切藻工坊', plantName: '青铜林材精切坊',
      cost: { knowledge: 1280, lumber: 300, bronze: 16, gold: 320 },
      eff: '解锁青铜锯木坊，接力破开早期伐木林营的高蠕变陡墙',
      oceanEff: '解锁合金切藻坊，接力破开早期巨藻采割营的高蠕变陡墙'
    },
    {
      id: 'deep_quarry', era: 2, domain: 'geo', prereqs: ['bronze_smelting'],
      name: '深层石矿采场', oceanName: '深崖采礁场',
      cost: { knowledge: 1440, stone: 320, bronze: 18, gold: 360 },
      eff: '解锁深层采石场，接力破开浅层采石坑高墙并大增陶土产出',
      oceanEff: '解锁深崖采礁场，接力破开浅表玄武坑高墙并大增深海硅泥产出'
    },
    {
      id: 'city_academy', era: 2, domain: 'soc', prereqs: ['civic_classes', 'coinage_bank'],
      name: '城邦书院与实证学派', oceanName: '城礁学院与实证学派',
      cost: { knowledge: 1620, pottery_brick: 34, bronze: 20, gold: 460 },
      eff: '解锁城邦书院(+2学者岗+大上限)、档案馆扩容演化与「实证田野考察」法典！',
      oceanEff: '解锁城礁学院(+2铭典学者岗+大上限)、铭典馆扩容演化与「实证海域考察」法典！'
    },
    {
      id: 'townhouse_plan', era: 2, domain: 'eng', prereqs: ['deep_quarry', 'bronze_sawmill'],
      name: '城邦联排砖宅', oceanName: '城礁连廊砖居',
      cost: { knowledge: 1800, pottery_brick: 36, bronze: 22, gold: 480 },
      eff: '老建筑演化：夯土长屋降蠕变 -0.05；解锁接力「城邦联排宅(+4口+税基)」',
      oceanEff: '老设施演化：礁砖长巢降蠕变 -0.05；解锁接力「城礁连廊居(+4口+税基)」'
    },
    {
      id: 'retort_kiln', era: 2, domain: 'geo', prereqs: ['bronze_smelting', 'bronze_sawmill'],
      name: '焖烧炭窑与焦油回收', oceanName: '闭环热泉与沥青回收',
      cost: { knowledge: 1980, pottery_brick: 38, bronze: 24, charcoal: 160 },
      eff: '解锁木焦油与焦油防腐闭环槽，老焙烧窑降蠕变 -0.04 且大幅省木！',
      oceanEff: '解锁深海沥青胶与沥青封舱闭环槽，老热泉沉积腔降蠕变 -0.04 且大幅省藻材！'
    },
    {
      id: 'irrigation_canal', era: 2, domain: 'bio', prereqs: ['deep_quarry'],
      name: '引水灌渠与生态复育', oceanName: '涌升导流与藻林保育',
      cost: { knowledge: 2180, stone: 380, pottery_brick: 34, gold: 520 },
      eff: '解锁引水灌渠、育林复育场、生态共生公社与林渔休养法，老农田降蠕变增产！',
      oceanEff: '解锁涌升导流渠、巨藻保育床、深海生态共生盟与藻礁休养法，老潮汐藻田降蠕变增产！'
    },
    {
      id: 'slag_cement', era: 2, domain: 'geo', prereqs: ['deep_quarry', 'retort_kiln'],
      name: '矿渣火山灰水泥', oceanName: '沉降矿渣礁泥工艺',
      cost: { knowledge: 2400, stone: 420, slag: 38, bronze: 26 },
      eff: '产业网闭环核心！建材可吃矿渣变废为宝；解锁青铜架构货栈，老货棚与坩埚炉降蠕变！',
      oceanEff: '产业网闭环核心！礁砖可吃压差矿渣变废为宝；解锁洋流青铜货站，老货棚与青铜舱降蠕变！'
    },
    {
      id: 'atelier_guild', era: 2, domain: 'soc', prereqs: ['river_port', 'retort_kiln'],
      name: '精工消费品作坊', oceanName: '珠晶精工作坊',
      cost: { knowledge: 2640, fabric: 24, bronze: 26, gold: 680 },
      eff: '解锁精工消费品与作坊，高溢价创收并大幅稳定商贾市民阶层满意',
      oceanEff: '解锁珠晶工艺品与精工坊，高溢价创收并大幅稳定洋商市民阶层满意'
    },
    {
      id: 'civic_theatre', era: 2, domain: 'soc', prereqs: ['atelier_guild', 'townhouse_plan'],
      name: '城邦剧场与文旅广场', oceanName: '回声共鸣文旅广场',
      cost: { knowledge: 2880, pottery_brick: 44, resin_goods: 12, gold: 820 },
      eff: '解锁城邦剧场与广场，抬高士气上限并按奇观/丰碑阶数持续收商旅税！',
      oceanEff: '解锁回声共鸣广场，抬高士气上限并按巨构/浮雕碑阶数持续收洋旅税！'
    },
    {
      id: 'watermill_wheel', era: 2, domain: 'eng', prereqs: ['irrigation_canal', 'bronze_sawmill'],
      name: '水车磨坊动力', oceanName: '洋流磨轮动力',
      cost: { knowledge: 3150, lumber: 460, bronze: 30, gold: 780 },
      eff: '解锁水车磨坊（青铜期放大全局食源 +12%，铁器期原地升维供零污染机械轴功率）',
      oceanEff: '解锁洋流磨轮（青铜期放大全局藻源 +12%，铁器期原地升维供零污染涡轮功率）'
    },
    {
      id: 'civic_notes', era: 2, domain: 'soc', prereqs: ['coinage_bank', 'townhouse_plan', 'atelier_guild'],
      name: '民户票据与联保国库', oceanName: '城礁民户联保宝库',
      cost: { knowledge: 3420, bronze: 28, resin_goods: 14, gold: 1050 },
      eff: '老建筑纵向升维：所有长屋/联排宅大幅扩容金币上限，且每名人口额外 +35 金币上限！',
      oceanEff: '老设施纵向升维：所有长巢/连廊居大幅扩容珠贝上限，且每名族民额外 +35 珠贝上限！'
    },
    {
      id: 'bronze_astronomy', era: 2, domain: 'eng', prereqs: ['city_academy', 'slag_cement'],
      name: '青铜浑仪与观象台', oceanName: '合金潮汐观测塔',
      cost: { knowledge: 3720, pottery_brick: 48, bronze: 36, gold: 1120 },
      eff: '解锁天象观象台！吃大气清晰度绿区红利爆发知识并产工程实证样本',
      oceanEff: '解锁深海潮汐观测塔！吃水体溶氧绿区红利爆发知识并产工程实证样本'
    },
    {
      id: 'canal_toll_project', era: 2, domain: 'eng', prereqs: ['river_port', 'civic_theatre'],
      name: '运河关税与分期丰碑', oceanName: '洋流关税与纪元丰碑',
      cost: { knowledge: 4050, pottery_brick: 52, bronze: 34, gold: 1320 },
      eff: '解锁可重复 ARPA 分期基建「大运河关税局」与「文明纪元丰碑」',
      oceanEff: '解锁可重复 ARPA 分期基建「深海洋流关税枢纽」与「深海纪元浮雕碑」'
    },
    {
      id: 'bronze_wonder_plan', era: 2, domain: 'eng', prereqs: ['canal_toll_project', 'bronze_astronomy'],
      name: '青铜通海奇观规划', oceanName: '热泉导流灯塔规划',
      cost: { knowledge: 4400, pottery_brick: 56, bronze: 42, gold: 1480 },
      eff: '解锁青铜分期奇观「青铜通海大灯塔」（支持 1%/10%/25% 分期投入）',
      oceanEff: '解锁热泉青铜分期巨构「热泉导流灯塔」（支持 1%/10%/25% 分期投入）'
    },
    {
      id: 'charter_codex', era: 2, domain: 'soc', prereqs: ['city_academy', 'civic_notes'],
      name: '成文法典扩容', oceanName: '深海成文法典扩容',
      cost: { knowledge: 4780, resin_goods: 18, gold: 1650 },
      eff: '法典槽上限 +1，并解锁进阶法典（总体动员 / 水文共治），激活核心法典共振！',
      oceanEff: '法典槽上限 +1，并解锁进阶法典（总体动员 / 洋流共治），激活核心法典共振！'
    },
    {
      id: 'corridor_hegemony', era: 2, domain: 'soc', prereqs: ['river_port', 'charter_codex'],
      name: '跨流域整合条约', oceanName: '跨洋流整合条约',
      cost: { knowledge: 5180, bronze: 40, resin_goods: 20, gold: 1880 },
      eff: '周边城邦影响力达 50% 可重金买断、满 100% 可免费和平并入并永久激活专属红利！',
      oceanEff: '周边城礁影响力达 50% 可重贝买断、满 100% 可免费和平并入并永久激活专属红利！'
    },
    {
      id: 'iron_prospecting', era: 2, domain: 'geo', prereqs: ['bronze_astronomy', 'slag_cement'],
      name: '磁铁矿脉与深层勘探', oceanName: '深渊磁矿与热碳勘探',
      cost: { knowledge: 5600, bronze: 46, charcoal: 280, gold: 1950 },
      eff: '解锁 Tier 3 深井地貌勘探（可发现磁铁矿脉、古煤田与高纯硅砂带）',
      oceanEff: '解锁 Tier 3 深渊海床勘探（可发现磁铁岩脉、深渊热碳矿床与晶化硅砂岭）'
    },
    {
      id: 'iron_dawn', era: 2, domain: 'eng', prereqs: ['iron_prospecting', 'charter_codex', 'watermill_wheel'],
      name: '铁器与机械时代破晓', oceanName: '深渊铁器与涡轮破晓',
      cost: { knowledge: 6150, bronze: 58, pottery_brick: 68, gold: 2400 },
      eff: '迈入 Era 3 铁器与机械时代！开启高炉精钢、光学玻璃、机械动力与活字印刷革命',
      oceanEff: '迈入 Era 3 深渊铁器期！开启压差精钢、深海晶镜、涡轮动力与声光刻藏革命',
      advancesEra: 3
    },

    // ======================= ERA 3: 铁器与机械时代 (21 项) =======================
    {
      id: 'iron_mining', era: 3, domain: 'geo', prereqs: ['iron_dawn'],
      name: '深井铁矿开采', oceanName: '深渊磁铁岩开采',
      cost: { knowledge: 6750, bronze: 48, gold: 2200 },
      eff: '解锁铁矿石；老建筑演化：铜锡矿井降蠕变 -0.04 并原地同步采出铁矿！',
      oceanEff: '解锁磁铁岩矿；老设施演化：热泉矿井降蠕变 -0.04 并原地同步采出磁铁岩！'
    },
    {
      id: 'iron_smelting', era: 3, domain: 'geo', prereqs: ['iron_mining'],
      name: '鼓风高炉与熟铁', oceanName: '熔岩压差腔与精铁',
      cost: { knowledge: 7450, iron_ore: 220, charcoal: 280, pottery_brick: 64 },
      eff: '解锁熟铁锭与鼓风高炉，城邦营垒同步换装铁甲提升战力，解锁铜脉 Lv.3 升级',
      oceanEff: '解锁深海精铁与熔岩裂隙压差熔析腔（电化学/熔岩耦合还原），礁壁卫垒同步换装精铁甲'
    },
    {
      id: 'coal_mining', era: 3, domain: 'geo', prereqs: ['iron_smelting'],
      name: '深井煤炭采掘', oceanName: '深渊热碳采掘',
      cost: { knowledge: 8250, iron: 26, lumber: 680, gold: 2800 },
      eff: '解锁煤炭、深井煤矿与煤矿工岗位，打破炭窑林耗瓶颈',
      oceanEff: '解锁深渊热碳、深渊硫碳井与硫碳采掘工岗位，打破藻材浓缩瓶颈'
    },
    {
      id: 'silica_sifting', era: 3, domain: 'geo', prereqs: ['iron_smelting'],
      name: '水力硅砂分选', oceanName: '洋流晶砂分选',
      cost: { knowledge: 9050, iron: 28, stone: 720, gold: 2950 },
      eff: '解锁高纯硅砂；老建筑演化：深层采石场原地析出高纯硅砂！',
      oceanEff: '解锁晶化硅砂；老设施演化：深崖采礁场原地析出晶化硅砂！'
    },
    {
      id: 'coking_process', era: 3, domain: 'geo', prereqs: ['coal_mining'],
      name: '煤炭干馏炼焦', oceanName: '热碳精馏闭环',
      cost: { knowledge: 9950, coal: 260, iron: 34, pottery_brick: 75 },
      eff: '解锁炼焦工艺路线，原煤高速转高热炭焦并副产大量焦油',
      oceanEff: '解锁热碳精馏工艺，深渊热碳高速转为高密硫碳并副产大量沥青胶'
    },
    {
      id: 'iron_warehouse_tech', era: 3, domain: 'eng', prereqs: ['iron_smelting'],
      name: '铁箍大宗货仓', oceanName: '精铁加压大仓',
      cost: { knowledge: 10900, iron: 38, pottery_brick: 82, gold: 3400 },
      eff: '解锁低蠕变「铁箍大宗货仓(+3,600 m³)」，老货栈与票号同步换熟铁大幅扩容！',
      oceanEff: '解锁低蠕变「深海压力大仓(+3,600 m³)」，老货站与宝库同步换精铁大幅扩容！'
    },
    {
      id: 'steel_crucible', era: 3, domain: 'geo', prereqs: ['coking_process'],
      name: '高碳精钢冶炼', oceanName: '超压精钢合成',
      cost: { knowledge: 12000, iron: 46, coal: 320, gold: 3800 },
      eff: '解锁高碳精钢，并开放高炉「焦煤过载鼓风」与「水力/热泉洁净精炼」双流派！',
      oceanEff: '解锁超压精钢，并开放压差熔析腔「超临界高压过载」与「洋流电化学超纯合成」双流派！'
    },
    {
      id: 'geared_shaft', era: 3, domain: 'eng', prereqs: ['steel_crucible'],
      name: '齿轮主轴机械传动', oceanName: '洋流涡轮主轴传动',
      cost: { knowledge: 13200, iron: 48, steel: 26, gold: 4200 },
      eff: '老建筑纵向升维：所有水车磨坊原地兼供零污染机械轴功率，锯木坊提速！',
      oceanEff: '老设施纵向升维：所有洋流磨轮原地兼供零污染涡轮功率，合金切藻坊提速！'
    },
    {
      id: 'optical_glass', era: 3, domain: 'geo', prereqs: ['silica_sifting', 'steel_crucible'],
      name: '硅灰光学玻璃熔炼', oceanName: '晶砂矿碱生物矿化晶镜',
      cost: { knowledge: 14500, silica: 220, ash: 28, steel: 32 },
      eff: '解锁光学玻璃、光学玻璃窑与焦油+硅灰双闭环工艺！',
      oceanEff: '解锁深海晶镜、晶镜生物矿化腔与深海沥青晶镜双闭环工艺！'
    },
    {
      id: 'tenement_block', era: 3, domain: 'eng', prereqs: ['optical_glass', 'iron_warehouse_tech'],
      name: '多层砖石工坊公寓', oceanName: '深层拱顶工坊寓所',
      cost: { knowledge: 15900, pottery_brick: 95, iron: 54, glass: 16, gold: 4800 },
      eff: '解锁多层工坊公寓(+7口+大金库)，老联排宅换熟铁并降蠕变 -0.04！',
      oceanEff: '解锁深层拱顶寓所(+7口+大贝库)，老连廊居换精铁并降蠕变 -0.04！'
    },
    {
      id: 'movable_print', era: 3, domain: 'soc', prereqs: ['geared_shaft', 'optical_glass'],
      name: '机械活字印刷坊', oceanName: '声光晶纹刻藏局',
      cost: { knowledge: 17500, steel: 42, glass: 22, lumber: 950, gold: 5400 },
      eff: '解锁机械活字印刷坊（按学者×印刷坊乘法放大知识并吃水力/蒸汽机械功率！），档案馆同步扩容！',
      oceanEff: '解锁声光晶纹刻藏局（按铭典学者×刻藏局乘法放大知识并吃洋流/热压涡轮功率！），铭典馆同步扩容！'
    },
    {
      id: 'steam_power', era: 3, domain: 'eng', prereqs: ['geared_shaft'],
      name: '煤炭蒸汽增压机', oceanName: '深海热压涡轮机',
      cost: { knowledge: 19200, steel: 52, iron: 65, coal: 420, gold: 5900 },
      eff: '解锁煤炭蒸汽机（+7.5 机械功率并直增高炉与印刷坊 +18%/座，解锁深层煤田 Lv.3）',
      oceanEff: '解锁深海热压涡轮机（+7.5 涡轮功率并直增熔析腔与刻藏局 +18%/座，解锁深渊热碳矿床 Lv.3）'
    },
    {
      id: 'scrubber_ecology', era: 3, domain: 'bio', prereqs: ['steam_power', 'optical_glass'],
      name: '沉淀洗涤生态闭环', oceanName: '深海沉降净化闭环',
      cost: { knowledge: 21000, steel: 48, glass: 26, pottery_brick: 110, gold: 6200 },
      eff: '解锁沉淀洗涤生态站与晴空禁烟令，主动回收废料冲击 100% 产业网完整度！',
      oceanEff: '解锁深海沉降净化站与清流降排令，主动回收废料冲击 100% 产业网完整度！'
    },
    {
      id: 'imperial_encyclopedia', era: 3, domain: 'soc', prereqs: ['movable_print'],
      name: '皇家大典分期编纂', oceanName: '全域总典分期编纂',
      cost: { knowledge: 23000, glass: 30, steel: 54, gold: 6800 },
      eff: '解锁可重复分期基建「皇家大典编纂」（每级全局知识上限 +14%、学者 +8%）',
      oceanEff: '解锁可重复分期基建「深海全域总典编纂」（每级全局知识上限 +14%、铭典学者 +8%）'
    },
    {
      id: 'imperial_charter', era: 3, domain: 'soc', prereqs: ['movable_print', 'tenement_block', 'civic_notes'],
      name: '帝国大宪章', oceanName: '深海大宪章',
      cost: { knowledge: 25200, resin_goods: 36, glass: 28, gold: 7600 },
      eff: '法典槽上限 +1，并解锁终阶「精密公差法典」，全面释放高阶法典共振！'
    },
    {
      id: 'precision_optics', era: 3, domain: 'eng', prereqs: ['optical_glass', 'movable_print'],
      name: '精密天文星表与度量', oceanName: '深海晶镜声波星表',
      cost: { knowledge: 27600, glass: 38, steel: 60, gold: 8200 },
      eff: '老建筑纵向升维：所有观象台换装光学玻璃，知识产出 ×2.22、上限 +1,200、工程样本翻倍！',
      oceanEff: '老设施纵向升维：所有观测塔换装深海晶镜，知识产出 ×2.22、上限 +1,200、工程样本翻倍！'
    },
    {
      id: 'iron_wonder_plan', era: 3, domain: 'eng', prereqs: ['scrubber_ecology', 'precision_optics'],
      name: '星火大熔炉奇观规划', oceanName: '深渊热核穹顶规划',
      cost: { knowledge: 30200, steel: 78, glass: 38, pottery_brick: 130, gold: 9200 },
      eff: '解锁铁器分期奇观「星火大熔炉穹顶」（支持 1%/10%/25% 分期投入）',
      oceanEff: '解锁深渊分期巨构「深渊热核穹顶」（支持 1%/10%/25% 分期投入）'
    },
    {
      id: 'continental_grid', era: 3, domain: 'eng', prereqs: ['scrubber_ecology', 'imperial_charter'],
      name: '全域产运统筹网', oceanName: '全域洋流产运网',
      cost: { knowledge: 33200, steel: 92, glass: 44, gold: 10500 },
      eff: '产业网协同上限 +12%、商帮可接订单 +1 且订单/商馆收益 +18%、通用物理仓容 +18%'
    },
    {
      id: 'planetary_unification', era: 3, domain: 'soc', prereqs: ['continental_grid', 'corridor_hegemony'],
      name: '星球大一统宪章', oceanName: '沧海大一统宪章',
      cost: { knowledge: 36500, steel: 105, resin_goods: 48, gold: 12000 },
      eff: '整合全星球协作网络：全产出 +14%、知识上限 +22%（每多一统 1 座城邦再额外 +3% 产出/+4% 知识上限！）',
      oceanEff: '整合沧海全域协作网络：全产出 +14%、铭典上限 +22%（每多一统 1 座城礁再额外 +3% 产出/+4% 铭典上限！）'
    },
    {
      id: 'thermodynamic_law', era: 3, domain: 'eng', prereqs: ['precision_optics', 'imperial_encyclopedia'],
      name: '热力学与能量守恒', oceanName: '深海热力学与守恒律',
      cost: { knowledge: 40000, steel: 120, glass: 58, gold: 13500 },
      eff: '奠定现代物理与工业化基石：全科研与加工效率 +16%，为星火临界跃迁铺路'
    },
    {
      id: 'spark_ignition', era: 3, domain: 'eng', prereqs: ['planetary_unification', 'thermodynamic_law', 'iron_wonder_plan'],
      name: '临界星火点火', oceanName: '深海临界星火点亮',
      cost: { knowledge: 44000, steel: 150, glass: 72, gold: 16500 },
      eff: '解锁「T1 临界星火重置」与 CRISPR 基因改造，收官本轮并携带星火余烬开启高阶新周目！'
    }
  ];

  const TECH_BY_ID = Object.fromEntries(TECHS.map(t => [t.id, t]));

  function getTechName(id, isAquatic, cladeRuleId) {
    const t = TECH_BY_ID[id];
    if (!t) return id;
    if (isAquatic && t.oceanName) return t.oceanName;
    if (!isAquatic && cladeRuleId === 'plant_photosyn' && t.plantName) return t.plantName;
    if (!isAquatic && cladeRuleId === 'fungi_compost' && t.fungiName) return t.fungiName;
    return t.name;
  }

  function getTechEff(id, isAquatic, cladeRuleId) {
    const t = TECH_BY_ID[id];
    if (!t) return '';
    if (isAquatic && t.oceanEff) return t.oceanEff;
    if (!isAquatic && cladeRuleId === 'plant_photosyn' && t.plantEff) return t.plantEff;
    if (!isAquatic && cladeRuleId === 'fungi_compost' && t.fungiEff) return t.fungiEff;
    return t.eff || '';
  }

  return {
    TECHS,
    TECH_BY_ID,
    getTechName,
    getTechEff
  };
});
