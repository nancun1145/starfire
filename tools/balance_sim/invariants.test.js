#!/usr/bin/env node
'use strict';

// 星火 Sim Core V3 · 自动化不变量与零漏洞回归测试套件
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const SIM = require('../../js/sim/index');
const D = SIM.data;

let passed = 0;
let failed = 0;

function test(name, fn) {
  try {
    fn();
    console.log(`  [PASS] ${name}`);
    passed++;
  } catch (e) {
    console.error(`  [FAIL] ${name}\n    ${e.stack || e.message}`);
    failed++;
  }
}

console.log('=== Starfire Sim Core V3 · Invariants & Zero-Leak Test Suite ===\n');

// 1. 纯逻辑边界：0 DOM / 0 WebGL / 0 localStorage
test('1. 0 DOM / 0 WebGL / 0 localStorage in js/data/* and js/sim/*', () => {
  const dirs = [path.resolve(__dirname, '../../js/data'), path.resolve(__dirname, '../../js/sim')];
  const forbidden = /\b(document\.|window\.|localStorage|sessionStorage|THREE\.|AudioContext|HTMLElement)\b/;
  for (const dir of dirs) {
    for (const f of fs.readdirSync(dir)) {
      if (!f.endsWith('.js')) continue;
      const raw = fs.readFileSync(path.join(dir, f), 'utf8');
      const codeOnly = raw.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
      assert.strictEqual(forbidden.test(codeOnly), false, `Forbidden browser global in ${f}`);
    }
  }
});

// 2. 彻底移除无感的耐储干粮 rations
test('2. No rations resource anywhere in data or UI snapshot', () => {
  assert.strictEqual(D.BASE_RES_BY_ID.rations, undefined);
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  const ui = eng.getUISnapshot();
  assert.strictEqual(ui.resources.some(r => r.id === 'rations'), false);
});

// 3. Era 0 V3.1 三幕对称生物圈：3 资源守恒、N/K 四位一体（拥挤过载/minPop 硬门/幂次代谢）、大考①硬闸门防套娃、大考②迁至 Tier 3、分阶护甲穿透与 3 场大考觉醒
test('3. Era 0 V3.1: 3-res conservation, N/K crowding & minPop gates, anti-stacking gate, Tier 3 snowball, tiered armor & awakening', () => {
  const eng = SIM.createEngine({ planetSeed: 42 });
  assert.strictEqual(eng.state.era, 0);
  const ui0 = eng.getUISnapshot();
  assert.strictEqual(ui0.era, 0);
  assert.strictEqual(ui0.resources.length, 0);
  assert.strictEqual(ui0.buildings.length, 0);
  assert.strictEqual(ui0.techsAvailable.length, 0);
  assert.deepStrictEqual(ui0.evolution.resources.map(r => r.id), ['gene'], 'Only gene unlocked at t=0');
  assert.deepStrictEqual(ui0.evolution.activeStructs.map(s => s.id), ['lipid_membrane'], 'Only lipid_membrane unlocked at t=0');
  assert.strictEqual(ui0.evolution.availableForkGroups.length, 0, 'Zero forks at t=0');
  assert.strictEqual(ui0.evolution.routeOutlook.unlocked, false, 'Route outlook hidden before eukaryote');
  assert.strictEqual(ui0.evolution.carryingCap, 150, 'Starts in hydrothermal vent (K=150)');
  assert.strictEqual(ui0.evolution.biosphere.nutrients, undefined, 'Redundant nutrients bar must be removed');
  assert.strictEqual(ui0.evolution.biosphere.rivals, undefined, 'Redundant rivals bar must be removed');
  assert.strictEqual(ui0.evolution.biosphere.detritus, undefined, 'Redundant detritus bar must be removed');
  assert.ok(typeof ui0.evolution.biosphere.nicheMult === 'number', 'Orthogonal nicheMult must be exposed');
  assert.strictEqual(eng.getVisualSnapshot().layer, 'L0');

  // 严格点击守恒：未解锁 atp/biomass 时点击拒绝；解锁后严格耗前置原料
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'atp' }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'biomass' }).ok, false);
  for (let i = 0; i < 6; i++) eng.dispatch({ type: 'evo_click', target: 'gene' });
  assert.ok(eng.state.evo.gene >= 6 && eng.state.evo.pop > 2, 'Gene click increases gene and nudges early pop');

  // 解锁形成细胞与原核代谢，验证 ATP 解锁与严格 1.5 gene -> atp 守恒
  eng.state.evo.gene = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'lipid_membrane' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'lipid_vesicle' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'rna_translation' }).ok, true);
  assert.strictEqual(eng.state.evo.unlockedRes.atp, true, 'rna_translation unlocks ATP');
  const geneBeforeAtp = eng.state.evo.gene;
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'atp' }).ok, true);
  assert.ok(Math.abs((geneBeforeAtp - eng.state.evo.gene) - 1.5) < 1e-6, 'ATP click must strictly consume 1.5 gene');

  // 购买跨膜质子泵，推进摆尾游动验证浅海光亮带 K 跃升 (150 -> 1600)
  eng.state.evo.atp = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'mitochondrion' }).ok, true);
  const mitoBefore = eng.getUISnapshot().evolution.activeStructs.find(s => s.id === 'mitochondrion');
  assert.strictEqual(mitoBefore.name, '跨膜质子泵');
  const atpCapBeforeAero = eng.getUISnapshot().evolution.resources.find(r => r.id === 'atp').cap;

  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'nucleic_replication' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'innate_immunity' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'motility' }).ok, true);
  assert.ok(eng.getUISnapshot().evolution.carryingCap >= 1600, 'motility must unlock photic_sea (K >= 1600)');

  // 验证 N/K 拥挤过载告警 + 扩 K 立即缓解 + eukaryote 硬性种群门槛 (minPop = 1200)
  eng.state.evo.pop = 1520; // > 90% of 1600
  const stCrowd = SIM.formulas.computeEvoStats(eng.state);
  assert.strictEqual(stCrowd.crowdingState, 'overcrowded', 'pop/K > 90% must trigger overcrowded state');
  assert.ok(stCrowd.crowdingMult < 0.95, 'Overcrowding must penalize biosphere feed efficiency');
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'flagellum_cytoskeleton' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'flagellum_cytoskeleton' }).ok, true);
  const stRelief = SIM.formulas.computeEvoStats(eng.state);
  assert.notStrictEqual(stRelief.crowdingState, 'overcrowded', 'Expanding K via colonization organ must immediately relieve overcrowding');

  eng.state.evo.pop = 900; // < 1200 minPop
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'eukaryote' }).ok, false, 'eukaryote must enforce minPop >= 1200');
  eng.state.evo.pop = 1250;

  // 达成真核细胞触发【大氧化毒潮】实时 O2 遥测，验证公式驱动连续 debuff（O2 > 4% 启动，随 O2 攀升加剧）
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'eukaryote' }).ok, true);
  assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.id, 'great_oxidation');
  assert.strictEqual(eng.state.evo.cataclysm.phase, 'warning');
  const uiOxLow = eng.getUISnapshot().evolution.cataclysm;
  assert.ok(uiOxLow.telemetry && uiOxLow.telemetry.metricLabel.includes('O₂'), 'Great Oxidation must expose live O2 telemetry');
  assert.strictEqual(uiOxLow.severityPct, 0, 'O2 < 4.0% must start at 0% continuous severity');

  // 将 O2 推至 12% 检连续公式惩罚（尚未点出防线前），并验证【抗氧化酶系】切实减轻压制与抽血
  eng.state.evo.biosphere.oxygen = 12.0;
  const oxMidNoDef = SIM.formulas.getEvoCataclysmProfile('great_oxidation', eng.state.evo);
  eng.state.evo.biosphere.oxygen = 15.5;
  const oxHighNoDef = SIM.formulas.getEvoCataclysmProfile('great_oxidation', eng.state.evo);
  assert.ok(oxHighNoDef.severity > oxMidNoDef.severity && oxHighNoDef.peakProdMult < oxMidNoDef.peakProdMult, 'Higher O2 must continuously deepen formula debuff');

  // 逐级演化大氧化 3 节点过渡防御弧：抗氧化酶系 -> 过氧化物酶体与核膜加固 -> 胞吞囊泡与内吞膜系
  eng.state.evo.gene = 5000; eng.state.evo.atp = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, false, 'aerobic_respiration must reject before intermediate defense arc');
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'antioxidant_enzymes' }).ok, true);
  eng.state.evo.biosphere.oxygen = 12.0;
  const oxMidAntiox = SIM.formulas.getEvoCataclysmProfile('great_oxidation', eng.state.evo);
  assert.ok(oxMidAntiox.peakProdMult > oxMidNoDef.peakProdMult, 'antioxidant_enzymes must reduce Great Oxidation suppression');
  assert.ok(oxMidAntiox.dmgMult < oxMidNoDef.dmgMult, 'antioxidant_enzymes must reduce Great Oxidation drain');

  const armorBeforePerox = SIM.formulas.getEvoDefenseLevel(eng.state.evo);
  const geneCapBeforePerox = SIM.formulas.computeEvoStats(eng.state).caps.gene;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'peroxisome_envelope' }).ok, true);
  assert.strictEqual(SIM.formulas.getEvoDefenseLevel(eng.state.evo), armorBeforePerox + 3, 'peroxisome_envelope must add +3 armor');
  assert.ok(SIM.formulas.computeEvoStats(eng.state).caps.gene > geneCapBeforePerox, 'peroxisome_envelope must boost gene cap via cap_gene');

  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'phagocytosis_vesicle' }).ok, true);

  // 验证【大气氧选择压硬门禁 O2 >= 7.5%】：O2 低于 7.5% 时即使资源充足也严禁点出有氧呼吸！
  eng.state.evo.biosphere.oxygen = 1.4;
  eng.state.evo.gene = 5000; eng.state.evo.atp = 5000;
  const uiAeroLocked = eng.getUISnapshot().evolution.availableMilestones.find(n => n.id === 'aerobic_respiration');
  assert.ok(uiAeroLocked, 'aerobic_respiration must be visible after phagocytosis_vesicle');
  assert.strictEqual(uiAeroLocked.minOxygen, 7.5);
  assert.strictEqual(uiAeroLocked.oxyMet, false, 'oxyMet must be false when O2 < 7.5%');
  assert.strictEqual(uiAeroLocked.affordable, false, 'affordable must be false when O2 < 7.5%');
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, false, 'aerobic_respiration MUST reject when O2 < 7.5%');

  // 推进时间穿过 O2 预警 (warnSec=70: 1.4%->6.0%) 进入峰期，刚入峰期 (O2 ~6.3%) 依然锁定且存在真实氧化抽血
  eng.step(72);
  assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.phase, 'peak', 'Great Oxidation must enter peak when O2 >= 6.0%');
  assert.ok(eng.state.evo.biosphere.oxygen >= 6.0 && eng.state.evo.biosphere.oxygen < 7.5, `Expected early-peak O2 in [6.0, 7.5), got ${eng.state.evo.biosphere.oxygen}`);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, false, 'Early peak (O2 < 7.5%) must still lock aerobic_respiration');
  const stPeakPreAero = SIM.formulas.computeEvoStats(eng.state);
  assert.strictEqual(stPeakPreAero.cataclysm.immune, false, 'Pre-aerobic peak must NOT be immune');
  assert.ok(stPeakPreAero.peakDrains.gene > 0 && stPeakPreAero.popGrowthPerSec < 0, 'Pre-aerobic peak must inflict real drain & pop bleed');

  // 继续推进至 O2 >= 7.5%，立即突破【有氧呼吸】：跨膜质子泵原地升维 + 彻底免疫（0 抽血、0 压制、种群照常繁衍、ATP 正增益！）
  eng.step(12);
  assert.ok(eng.state.evo.biosphere.oxygen >= 7.5, `Expected O2 >= 7.5% mid-peak, got ${eng.state.evo.biosphere.oxygen}`);
  eng.state.evo.gene = 5000; eng.state.evo.atp = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, true, 'aerobic_respiration MUST succeed once O2 >= 7.5%');
  const mitoAfter = eng.getUISnapshot().evolution.activeStructs.find(s => s.id === 'mitochondrion');
  assert.strictEqual(mitoAfter.name, '内共生线粒体', 'mitochondrion must upgrade in-place after aerobic_respiration');
  assert.ok(eng.getUISnapshot().evolution.resources.find(r => r.id === 'atp').cap > atpCapBeforeAero, 'In-place mitochondrion upgrade must boost ATP cap');

  const stPeakImmune = SIM.formulas.computeEvoStats(eng.state);
  assert.strictEqual(stPeakImmune.cataclysm.immune, true, 'aerobic_respiration must grant COMPLETE immunity during Great Oxidation peak');
  assert.strictEqual(stPeakImmune.cataclysm.immuneIcon, '⚡');
  assert.strictEqual(stPeakImmune.catProfile.dmgMult, 0, 'Immune aerobic_respiration must have 0 dmgMult');
  assert.strictEqual(stPeakImmune.catProfile.popDrainRate, 0, 'Immune aerobic_respiration must have 0 popDrainRate');
  assert.strictEqual(stPeakImmune.catProfile.resDrainRate, 0, 'Immune aerobic_respiration must have 0 resDrainRate');
  assert.strictEqual(stPeakImmune.catProfile.peakProdMult, 1.0, 'Immune aerobic_respiration must have 0 production suppression');
  assert.strictEqual(stPeakImmune.peakDrains.gene, 0, 'Immune aerobic_respiration must have 0 gene drain');
  assert.ok(stPeakImmune.popGrowthPerSec > 0, 'Immune aerobic_respiration must resume normal positive pop growth');
  assert.ok(stPeakImmune.catProfile.atpPeakMult > 1.1, 'Immune aerobic_respiration must boost ATP production in high O2');

  // 硬闸门 #1 防连环大考套娃：大氧化毒潮未结束前，禁止进入【有性生殖与减数分裂】跨入第二幕！
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'sexual_reproduction' }).ok, false, 'sexual_reproduction MUST stay locked until great_oxidation completes');

  // 走完剩余大氧化峰期进入 boom（真核大爆发！）
  eng.step(55);
  assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.phase, 'boom', 'Surviving O2 peak to 16% must trigger boom');
  assert.strictEqual(eng.state.evo.completedCataclysms.great_oxidation, true);

  // 渡过大氧化后，硬闸门 #1 解锁，可点出有性生殖进入第二幕生命大分岔
  eng.state.evo.gene = 5000; eng.state.evo.atp = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'sexual_reproduction' }).ok, true);

  // 走章鱼族路线，验证多细胞不触发大考②，进入 Tier 3 霸主节点触发雪球地球（实时全球均温 °C + ATP 血包归零穿透惩罚！）
  const octPath = D.getEvolutionPathForSpecies('octigoran');
  for (const nid of octPath) {
    if (eng.state.evo.techs[nid]) continue;
    const nd = D.EVO_NODE_BY_ID[nid];
    eng.state.evo.gene = 250000; eng.state.evo.atp = 250000; eng.state.evo.biomass = 250000;
    if (nd && nd.minPop) eng.state.evo.pop = Math.max(eng.state.evo.pop, nd.minPop + 500);
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Octigoran node ${nid} failed`);
    if (nid === 'multicellular') {
      assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.id === 'snowball_earth', false, 'multicellular must NOT trigger Snowball Earth anymore');
      eng.state.evo.biomass = 0;
      const atpPreBio = eng.state.evo.atp;
      assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'biomass' }).ok, true);
      assert.ok(Math.abs((atpPreBio - eng.state.evo.atp) - 2.0) < 1e-6, 'Biomass click must strictly consume 2.0 ATP');
    }
    if (nid === 'mol_cephalopod') {
      // 等待大氧化 boom 结束后，Tier 3 霸主门槛触发雪球地球
      if (eng.state.evo.cataclysm && eng.state.evo.cataclysm.id === 'great_oxidation') eng.step(65);
      eng.step(1);
      assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.id, 'snowball_earth', 'Tier 3 entry must trigger Snowball Earth');
      // 硬闸门 #2：雪球地球峰期未过前，终阶前夜节点 mol_brain 严禁解锁，彻底杜绝大考②③套娃！
      eng.state.evo.pop = 350000;
      assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'mol_brain' }).ok, false, 'Penultimate node mol_brain MUST stay locked until snowball_earth completes');

      // 推进至雪球地球峰期（均温 <= 0°C），验证【ATP 血包归零惩罚】：种群流失 ×2.4 + 其余资源代谢僵直 ×0.50 + 手点救回立刻解除！
      eng.step(70);
      assert.strictEqual(eng.state.evo.cataclysm && eng.state.evo.cataclysm.phase, 'peak', 'Snowball Earth must enter peak when globalTempC <= 0');
      assert.ok(eng.state.evo.biosphere.globalTempC <= 0, 'Global temp must drop to <= 0C in Snowball peak');
      eng.state.evo.biosphere.globalTempC = -26.0;
      eng.state.evo.structs.ribozyme_core = 3;
      eng.state.evo.pop = 80000;
      eng.state.evo.atp = 5000;
      const stSafe = SIM.formulas.computeEvoStats(eng.state);
      assert.strictEqual(stSafe.cataclysm.reserveDepleted, false);
      assert.ok(stSafe.rates.gene > 0.5, 'Sanity: gene producer must be active before testing stall');
      eng.state.evo.atp = 0;
      const stDepleted = SIM.formulas.computeEvoStats(eng.state);
      assert.strictEqual(stDepleted.cataclysm.reserveDepleted, true, 'atp=0 during Snowball peak MUST set reserveDepleted=true');
      assert.ok(stDepleted.popGrowthPerSec < stSafe.popGrowthPerSec * 1.8, `Reserve depletion must sharply amplify pop bleed (safe=${stSafe.popGrowthPerSec}, dep=${stDepleted.popGrowthPerSec})`);
      assert.ok(stDepleted.rates.gene < stSafe.rates.gene * 0.65, `Reserve depletion must inflict ~50% metabolic stall on other resources (safe=${stSafe.rates.gene}, dep=${stDepleted.rates.gene})`);
      // 手点催化合成 ATP 抬过 0.5 立即抢救解除血包归零状态！
      eng.state.evo.gene = 5000;
      assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'atp' }).ok, true);
      assert.strictEqual(SIM.formulas.computeEvoStats(eng.state).cataclysm.reserveDepleted, false, 'Manual ATP click must immediately rescue reserveDepleted state');

      // 步过雪球地球冰封极值(-38°C) -> 火山解冻回温至 0°C 完成大考②
      for (let w = 0; w < 14 && !eng.state.evo.completedCataclysms.snowball_earth; w++) {
        eng.state.evo.gene = 250000; eng.state.evo.atp = 250000; eng.state.evo.biomass = 250000;
        eng.step(10);
      }
      assert.strictEqual(eng.state.evo.completedCataclysms.snowball_earth, true, 'Snowball Earth must complete after thawing to 0C');
    }
  }
  // 尚余末日撞击未完成时，禁止提前跳过大考觉醒；验证小行星距地与尘埃遮蔽直接压低日照！
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken' }).ok, false, 'Cannot awaken before surviving all 3 cataclysms');
  let sawDustDarkening = false;
  for (let i = 0; i < 45 && !eng.getUISnapshot().evolution.canAwaken; i++) {
    eng.state.evo.gene = 250000; eng.state.evo.atp = 250000; eng.state.evo.biomass = 250000;
    eng.step(5);
    const snap = eng.getUISnapshot().evolution;
    if (snap.cataclysm && snap.cataclysm.id === 'cretaceous_impact' && snap.cataclysm.phase === 'peak') {
      if (snap.biosphere.dustPct > 40 && snap.biosphere.sunlightPct < 55) sawDustDarkening = true;
    }
  }
  assert.strictEqual(sawDustDarkening, true, 'Impact dust veil must visibly darken biosphere sunlight during peak');
  const uiLeaf = eng.getUISnapshot();
  assert.strictEqual(uiLeaf.evolution.completedCataclysms.length, 3, 'All 3 geological cataclysms must complete before awakening');
  assert.strictEqual(uiLeaf.evolution.tierInfo.realm, 'animal_sea', 'Octigoran must reach Tier 3 animal_sea');
  assert.strictEqual(uiLeaf.evolution.activeStructs.length, 4, 'Exactly 4 organs visible in active Tier 3 realm');
  assert.ok(uiLeaf.evolution.solidifiedStructs.some(s => s.id === 'lipid_membrane' && s.count === 1), 'Prior Tier 1 lipid_membrane must stay solidified');
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken' }).ok, true);
  assert.strictEqual(eng.state.era, 1);
  assert.strictEqual(eng.state.origin.speciesId, 'octigoran');
  assert.ok(eng.state.origin.planetAffixId, 'Planet geological affix assigned');

  // 验证分阶护甲穿透：5 级 Tier 1 护甲抗大氧化有效，但面对基准 Lv.38 的小行星撞击减伤骤降！
  const t1Ev = { structs: { lipid_membrane: 5 }, techs: { kingdom_animal: true, multicellular: true, tetrapod_land: true } };
  const resOx = SIM.formulas.getEvoResilience(t1Ev, 5);
  const resAst = SIM.formulas.getEvoResilience(t1Ev, 38);
  assert.ok(resOx > resAst + 0.30, `Tier 1 armor must lose effectiveness vs Tier 3 benchmark (ox=${resOx}, ast=${resAst})`);

  // 验证白垩纪末撞击大考路线差异：真菌免疫（0甲 +6%，满甲 +18%）vs 深海 -45% vs 翼龙 +35%
  const fungiImpact0 = SIM.formulas.getEvoCataclysmProfile('cretaceous_impact', { techs: { kingdom_fungi: true }, biosphere: { dustPct: 100 } });
  const fungiImpactArm = SIM.formulas.getEvoCataclysmProfile('cretaceous_impact', { techs: { kingdom_fungi: true }, structs: { fng_antimicrobial: 5 }, biosphere: { dustPct: 100 } });
  const seaImpact = SIM.formulas.getEvoCataclysmProfile('cretaceous_impact', { techs: { kingdom_animal: true, multicellular: true, mol_cephalopod: true }, biosphere: { dustPct: 100 } });
  const landImpact = SIM.formulas.getEvoCataclysmProfile('cretaceous_impact', { techs: { kingdom_animal: true, multicellular: true, tetrapod_land: true }, biosphere: { dustPct: 100 } });
  const pteroImpact = SIM.formulas.getEvoCataclysmProfile('cretaceous_impact', { techs: { kingdom_animal: true, multicellular: true, tetrapod_land: true, sau_pterosaur: true }, biosphere: { dustPct: 100 } });
  assert.strictEqual(fungiImpact0.immune, true, 'Fungi must be immune to impact drain');
  assert.strictEqual(fungiImpact0.allPeakMult, 1.06, 'Unarmored Fungi must enjoy +6% feast during impact');
  assert.ok(fungiImpactArm.allPeakMult >= 1.15 && fungiImpactArm.allPeakMult <= 1.19, `Armored Fungi must scale toward +18% feast (got ${fungiImpactArm.allPeakMult})`);
  assert.ok(seaImpact.dmgMult < landImpact.dmgMult, 'Deep sea must take less impact damage than land');
  assert.ok(pteroImpact.dmgMult > landImpact.dmgMult, 'Pterosaur must suffer harsher impact damage');
  assert.ok(landImpact.peakProdMult < 0.75, 'Impact peak must enforce real metabolic suppression');
});

// 4. Era 1 第 1 秒严格零剧透
test('4. Era 1 Day-1 strict 2A zero-spoiler (no Era 2/3 leaks, no premature classes/ecology/trade)', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  const ui = eng.getUISnapshot();
  assert.strictEqual(ui.era, 1);
  assert.ok(ui.techsAvailable.every(t => t.era === 1));
  assert.ok(ui.buildings.every(b => b.era === 1));
  assert.strictEqual(ui.survey.unlocked, false);
  assert.strictEqual(ui.ecology.unlocked, false);
  assert.strictEqual(ui.trade.unlocked, false);
  assert.strictEqual(ui.governance.unlocked, false);
  assert.strictEqual(ui.projects.length, 0);
});

// 5. 水栖 5 族深度零陆地/明火词全字段审计（含建筑 desc/evoNotes、科技 eff、工艺、生态、明细账 breakdown、商帮、制度、工程、标本、日志与海洋器官分化）
test('5. All 5 aquatic species pass deep zero banned-word audit across EVERY UI field, specimens, breakdown & logs', () => {
  const banned = /明火|篝火|炭火|柴火|农田|伐木|陆地|薪柴|林地|煤炭|木炭|草木灰|旱荒|蓄牧|高炉|烧窑|活字印刷|粮仓|金库|近郊|远郊|冶炼/;
  for (const spId of ['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']) {
    const eng = SIM.createEngine({ skipEvolution: true, speciesId: spId });
    for (const tk of D.TECHS) eng.state.techs[tk.id] = true;
    for (const nd of D.SURVEY_NODES) {
      if (!eng.state.discoveredNodes.includes(nd.id)) eng.state.discoveredNodes.push(nd.id);
      eng.state.nodeLevels[nd.id] = 2;
    }
    for (const bld of D.BUILDINGS) eng.state.buildings[bld.id] = 2;
    for (const jb of D.JOBS) eng.state.jobs[jb.id] = 2;
    eng.state.pop = 30;
    eng.state.era = 3;
    for (const r of D.BASE_RESOURCES) eng.state.res[r.id] = 200;
    eng.state.marketShift = { id: 'drought_boom', ttl: 120 };
    eng._refreshDerived();
    const ui = eng.getUISnapshot();
    const text = [
      ui.eraName, ui.season, ui.weather,
      ...ui.origin.effects.map(e => e.name + e.desc),
      ...ui.resources.map(r => r.name + r.breakdown.map(b => b.label).join('')),
      ...ui.craftResources.map(r => r.name + r.breakdown.map(b => b.label).join('')),
      ...ui.specimens.map(sp => sp.name + sp.desc),
      ...ui.buildings.map(b => b.name + b.desc + b.evoNotes.join('') + (b.reqSurveyNodeName || '')),
      ...D.TECHS.map(tk => D.getTechName(tk.id, true) + D.getTechEff(tk.id, true)),
      ...ui.jobs.map(j => j.name + j.classLabel),
      ...ui.survey.nodes.map(n => n.name + n.desc + (n.gradeSummary || '') + (n.tradeSpecialtySummary || '')),
      ...ui.ecology.domains.map(d => d.name + d.greenDesc + d.redDesc),
      ...ui.ecology.webLinks.map(l => l.label),
      ...ui.ecology.processSlots.map(s => s.name + s.routes.map(r => r.name + r.desc).join('')),
      ui.trade.marketShift ? ui.trade.marketShift.name : '',
      ...ui.trade.polities.map(p => p.name + p.unifyBonusDesc + p.outposts.map(o => o.name + o.desc).join('')),
      ...ui.governance.regimes.map(r => r.name + r.desc),
      ...ui.governance.charters.map(c => c.name + c.desc),
      ...ui.governance.resonanceHints.map(r => r.name + r.desc),
      ...ui.governance.decrees.map(d => d.name + d.desc),
      ...ui.governance.classes.map(c => c.name + c.shortLabel + (c.bonusLabel || '')),
      ...ui.projects.map(p => p.name + p.desc + p.rankBonusDesc),
      ...ui.logs
    ].join(' | ');
    const m = text.match(banned);
    assert.strictEqual(m, null, `Aquatic species ${spId} leaked banned word: "${m && m[0]}"`);
  }
  // 验证海洋 Tier 3 器官对软体/节肢/鲸类无硬编码鱼类词泄漏，且陆生节肢/两栖/蜥形/海藻/地衣均定制专属生物学器官名称
  for (const cladeNode of ['bp_mollusc', 'arth_sea', 'mam_cetacean']) {
    const mockEvo = { techs: { kingdom_animal: true, multicellular: true, [cladeNode]: true }, structs: {} };
    for (const s of D.EVO_STRUCTURES.filter(x => x.realm === 'animal_sea')) {
      const disp = D.getStructureDisplayForEvo(s, mockEvo);
      assert.strictEqual(/鱼鳃|硬鳞/.test(disp.name + disp.desc), false, `${cladeNode} leaked fish organ copy in ${s.id}: ${disp.name}`);
    }
  }
  const t3Land = D.EVO_STRUCTURES.filter(x => x.realm === 'animal_land');
  for (const [cladeNode, minCust] of [['arth_arachnid', 4], ['tet_amphibian', 3], ['sau_reptile', 2], ['sau_pterosaur', 1]]) {
    const mockEvo = { techs: { kingdom_animal: true, multicellular: true, [cladeNode]: true }, structs: {} };
    const customizedCount = t3Land.filter(s => D.getStructureDisplayForEvo(s, mockEvo).name !== s.name).length;
    assert.ok(customizedCount >= minCust, `${cladeNode} must have >=${minCust} customized Tier 3 organ displays (got ${customizedCount})`);
  }
  // 验证巨藻/地衣也有专属 Tier 3 器官名称
  const kelpDisp = D.getStructureDisplayForEvo(D.EVO_STRUCT_BY_ID.plt_bark_resin, { techs: { plant_kelp: true }, structs: {} });
  assert.notStrictEqual(kelpDisp.name, D.EVO_STRUCT_BY_ID.plt_bark_resin.name, 'plant_kelp must override tree bark organ');
  const lichenDisp = D.getStructureDisplayForEvo(D.EVO_STRUCT_BY_ID.fng_ligninase, { techs: { fungi_lichen: true }, structs: {} });
  assert.notStrictEqual(lichenDisp.name, D.EVO_STRUCT_BY_ID.fng_ligninase.name, 'fungi_lichen must override woodrot ligninase organ');
});

// 6. 老建筑纵向演化：降蠕变 + 换料 + 功能升维
test('6. Vertical building evolution: creep drop, material swap, and functional morph', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.settlement = true;
  eng.state.buildings.hut = 5;
  eng.state.buildings.cellar = 3;
  eng.state.buildings.watermill = 2;
  eng._refreshDerived();
  const hutCostBefore = SIM.formulas.getBuildingCost(eng.state, 'hut', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  const cellarCostBefore = SIM.formulas.getBuildingCost(eng.state, 'cellar', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  assert.ok(cellarCostBefore.stone > 0 && !cellarCostBefore.pottery_brick);
  assert.strictEqual(eng.getComputed().mechPower.water, 0);

  // 触发演化科技
  eng.state.techs.timber_frame = true;
  eng.state.techs.amphora_storage = true;
  eng.state.techs.geared_shaft = true;
  eng._refreshDerived();
  const hutCostAfter = SIM.formulas.getBuildingCost(eng.state, 'hut', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  const cellarCostAfter = SIM.formulas.getBuildingCost(eng.state, 'cellar', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  assert.ok(hutCostAfter.lumber < hutCostBefore.lumber, 'hut lumber cost must drop after timber_frame creep reduction');
  assert.ok(!cellarCostAfter.stone && cellarCostAfter.pottery_brick > 0, 'cellar must swap stone -> pottery_brick');
  assert.ok(eng.getComputed().mechPower.water > 3, 'watermill must morph to generate mechanical power after geared_shaft');
});

// 7. 支柱 ① V3.2 地形探索与勘探：近郊 0 人直探 vs 远郊真实人口探险 + Lv.0 零产出 + 直升两级 + 治污 + 主城建筑门控 + 真实开采小队人口守恒 + 奇观基石 -20%
test('7. Pillar 1 V3.2: Near/Far exploration, Lv.0 zero yield, Jump+2, pollution cure, building gates, real mining crew & wonder -20%', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.settlement = true;
  eng.state.techs.stone_tools = true;
  eng.state.techs.farming = true;
  eng.state.techs.quarrying = true;
  eng.state.techs.pottery_kiln = true;
  eng.state.techs.irrigation_canal = true;
  eng.state.techs.copper_mining = true;
  eng.state.techs.stone_wonder_plan = true;
  eng._refreshDerived();

  // 初始仅探明 alluvial_grove 且为 Lv.0（0产出，严禁派驻开采小队！）
  assert.strictEqual(eng.state.nodeLevels.alluvial_grove, 0);
  assert.strictEqual(eng.state.activeNodes.length, 0);
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'alluvial_grove' }).ok, false, 'Lv.0 site MUST reject mining crew assignment');

  // 主城建筑地形前置门控：未探明 fertile_river_valley 严禁建 irrigation！
  eng.state.res.stone = 500; eng.state.res.pottery_brick = 50; eng.state.res.tools = 50; eng.state.res.gold = 500; eng.state.res.lumber = 500;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'build', buildingId: 'irrigation' }).ok, false, 'irrigation MUST be blocked until fertile_river_valley is discovered');

  // 近郊直探（0 闲置人口即可直接踏勘 fertile_river_valley！）
  assert.strictEqual(SIM.formulas.getUnemployedPop(eng.state), 0);
  assert.strictEqual(eng.dispatch({ type: 'survey_explore', nodeId: 'fertile_river_valley' }).ok, true, 'Near terrain exploration must require 0 crew');
  eng.step(15);
  assert.ok(eng.state.discoveredNodes.includes('fertile_river_valley'), 'Near exploration must discover fertile_river_valley');
  assert.strictEqual(eng.state.nodeLevels.fertile_river_valley, 0, 'Newly discovered terrain MUST start at Lv.0 (0 yield)');
  // 探明后立即可建 irrigation！
  eng.state.res.stone = 500; eng.state.res.pottery_brick = 50; eng.state.res.tools = 50; eng.state.res.gold = 500;
  assert.strictEqual(eng.dispatch({ type: 'build', buildingId: 'irrigation' }).ok, true, 'Discovering fertile_river_valley must unlock irrigation');

  // 远郊探险（copper_vein 需 2 名真实闲置人口：0 闲置拒绝，给人口后占用 2 人，完成后自动归队！）
  assert.strictEqual(eng.dispatch({ type: 'survey_explore', nodeId: 'copper_vein' }).ok, false, 'Far expedition MUST reject when unemployed < exploreCrew');
  for (const j of D.JOBS) eng.state.jobs[j.id] = 0;
  eng.state.jobs.farmer = 1;
  eng.state.pop = 5; // 1 farmer + 4 unemployed
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'survey_explore', nodeId: 'copper_vein' }).ok, true, 'Far expedition must succeed with >= 2 unemployed');
  assert.strictEqual(SIM.formulas.getSurveyCrewUsage(eng.state).farExploreCrew, 2);
  assert.strictEqual(SIM.formulas.getUnemployedPop(eng.state), 2, 'Far expedition must deduct real citizens from unemployed');
  eng.step(20);
  assert.ok(eng.state.discoveredNodes.includes('copper_vein'), 'Far expedition must discover copper_vein');
  assert.strictEqual(SIM.formulas.getSurveyCrewUsage(eng.state).farExploreCrew, 0, 'Completed far expedition must return citizens');
  assert.strictEqual(eng.state.nodeLevels.copper_vein, 0, 'Newly discovered far site must start at Lv.0');

  // 直升两级（Lv.0 -> Lv.2 享 92% 统筹折扣 + 跳过 Lv.1 高污 + 激活巨石奇观基石 -20% 折扣！）
  assert.strictEqual(eng.dispatch({ type: 'survey_explore', nodeId: 'flint_outcrop' }).ok, true);
  eng.step(14);
  const wonderBaseStone = SIM.formulas.getProjectStepCost(eng.state, 'wonder_stone', 100, eng.getComputed().civic).stone;
  eng.state.res.lumber = 500; eng.state.res.stone = 500; eng.state.res.tools = 50;
  const jumpCost = D.getSurveyUpgradeCost(D.SURVEY_NODE_BY_ID.flint_outcrop, 0, 2);
  assert.strictEqual(eng.dispatch({ type: 'upgrade_node', nodeId: 'flint_outcrop', targetLevel: 2 }).ok, true, 'Jump +2 (Lv.0 -> Lv.2) must succeed');
  assert.strictEqual(eng.state.nodeLevels.flint_outcrop, 2);
  const wonderDiscStone = SIM.formulas.getProjectStepCost(eng.state, 'wonder_stone', 100, eng.getComputed().civic).stone;
  assert.ok(wonderDiscStone <= Math.round(wonderBaseStone * 0.81), `flint_outcrop Lv.2 must grant -20% wonder_stone discount (${wonderBaseStone} -> ${wonderDiscStone})`);

  // 真实开采小队人口守恒与轮换：锁定 1 farmer + 4 unemployed (pop=5)，flint_outcrop 占 2 人 + fertile_river_valley 占 2 人 = 0 闲置；第 3 处必被拒！
  for (const j of D.JOBS) eng.state.jobs[j.id] = 0;
  eng.state.jobs.farmer = 1;
  eng.state.pop = 5;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'upgrade_node', nodeId: 'fertile_river_valley', targetLevel: 1 }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'upgrade_node', nodeId: 'alluvial_grove', targetLevel: 1 }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'flint_outcrop' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'fertile_river_valley' }).ok, true);
  assert.strictEqual(SIM.formulas.getUnemployedPop(eng.state), 0, '2 active crews (4 pop) + 1 farmer = 5 pop -> 0 unemployed');
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'alluvial_grove' }).ok, false, 'Cannot staff 3rd mining crew when unemployed < crewReq');
  assert.strictEqual(eng.dispatch({ type: 'set_job', jobId: 'lumberjack', delta: 1 }).ok, true);
  assert.strictEqual(eng.state.jobs.lumberjack, 0, 'set_job MUST NOT steal citizens from active mining crews');
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'flint_outcrop' }).ok, true);
  assert.strictEqual(SIM.formulas.getUnemployedPop(eng.state), 2, 'Recalling mining crew must immediately free 2 citizens');
  assert.strictEqual(eng.dispatch({ type: 'toggle_node', nodeId: 'alluvial_grove' }).ok, true, 'Freed crew can immediately rotate to alluvial_grove');

  // 污染随升级解决验证：coal_basin Lv.1(-0.36 atmo) -> Lv.2(-0.10) -> Lv.3(0.0)
  const cb = D.SURVEY_NODE_BY_ID.coal_basin;
  assert.ok(cb.ecoImpact[1].atmo < cb.ecoImpact[2].atmo && cb.ecoImpact[3].atmo === 0, 'coal_basin pollution must drop Lv.1 -> Lv.2 -> 0 at Lv.3');
  assert.ok(jumpCost.lumber < (D.SURVEY_NODE_BY_ID.flint_outcrop.lv1Cost.lumber + D.SURVEY_NODE_BY_ID.flint_outcrop.lv2Cost.lumber), 'Jump +2 must apply 8% bundle engineering discount');
});

// 8. 支柱 ② 专属粮仓隔离 + 通用仓库滑条严格零误差守恒
test('8. Pillar 2: Dedicated cellar expands ONLY food cap; general warehouse sliders strictly conserve totalBulkVol', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.settlement = true;
  eng.state.techs.amphora_storage = true;
  eng._refreshDerived();
  const base = eng.getComputed();
  const baseVol = base.storagePool.totalBulkVol;
  const baseFood = base.caps.food;
  const baseStone = base.caps.stone;

  // 建 3 座专属粮仓地窖：只增 food 上限，通用仓库总 m³ 与石料上限纹丝不动！
  eng.state.buildings.cellar = 3;
  eng._refreshDerived();
  const withCellar = eng.getComputed();
  assert.strictEqual(withCellar.storagePool.totalBulkVol, baseVol, 'Dedicated cellar MUST NOT change general totalBulkVol');
  assert.strictEqual(withCellar.caps.stone, baseStone, 'Dedicated cellar MUST NOT change stone cap');
  assert.ok(withCellar.caps.food > baseFood + 600, 'Dedicated cellar must expand food cap substantially');

  // 建 2 座陶瓮通用仓库：扩充通用仓库 m³，并用滑条偏向石料，验证 ∑ allocatedVol === totalBulkVol 严格守恒！
  eng.state.buildings.amphora_depot = 2;
  eng._refreshDerived();
  const withDepot = eng.getComputed();
  assert.ok(withDepot.storagePool.totalBulkVol > baseVol + 1000, 'General warehouse must expand totalBulkVol');

  assert.strictEqual(eng.dispatch({ type: 'set_warehouse_alloc', resId: 'stone', weight: 10 }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'set_warehouse_alloc', resId: 'food', weight: 0 }).ok, true);
  const tilted = eng.getComputed();
  const sumAlloc = Object.values(tilted.storagePool.allocatedVol).reduce((a, v) => a + v, 0);
  assert.strictEqual(sumAlloc, tilted.storagePool.totalBulkVol, 'Sum of allocatedVol MUST strictly equal totalBulkVol');
  assert.ok(tilted.caps.stone > withDepot.caps.stone, 'Raising stone slider must expand stone cap');
  assert.strictEqual(tilted.storagePool.generalCaps.food, 0, 'Setting food slider to 0 zeroes its general warehouse share');
  assert.strictEqual(tilted.caps.food, tilted.storagePool.dedicatedCaps.food, 'Food still retains its full dedicated granary cap');
});

// 9. 支柱 ③ 产业网完整度闭环 & 蒸汽机无煤 0 功率守恒
test('9. Pillar 3: Industrial web closure boosts integrity & synergy; steam engine without coal yields 0 power', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.pottery_kiln = true;
  eng.state.techs.bronze_smelting = true;
  eng.state.techs.slag_cement = true;
  eng.state.techs.steam_power = true;
  eng.state.buildings.steam_engine = 2;
  eng.state.res.coal = 0;
  eng._refreshDerived();
  assert.strictEqual(eng.getComputed().mechPower.steam, 0, 'Steam engine with 0 coal MUST produce 0 power');

  // 未闭环（默认 sun_brick + basic_tillage）vs 全闭环（slag_cement_route + ash_rotation）
  const openIntegrity = eng.getComputed().web.integrity;
  eng.dispatch({ type: 'set_process_route', slotId: 'masonry_proc', routeId: 'slag_cement_route' });
  eng.dispatch({ type: 'set_process_route', slotId: 'agri_proc', routeId: 'ash_rotation' });
  const closedIntegrity = eng.getComputed().web.integrity;
  assert.ok(closedIntegrity > openIntegrity + 15, `Closing slag+ash loops must boost webIntegrity (${openIntegrity} -> ${closedIntegrity})`);

  // 冶金炉无燃料严禁白嫖产青铜，且 0 库存下绝不产生净负燃料消耗
  eng.state.buildings.bronze_smelter = 4;
  eng.state.jobs.smelter = 8;
  eng.state.res.copper = 200;
  eng.state.res.tin = 200;
  eng.state.res.charcoal = 0;
  eng.state.buildings.kiln = 0;
  eng._refreshDerived();
  assert.strictEqual(eng.getComputed().rates.bronze || 0, 0, 'Smelter with 0 charcoal & 0 kiln MUST produce 0 bronze');
  eng.state.techs.charcoal_kiln = true;
  eng.state.buildings.kiln = 2;
  eng.state.res.lumber = 500;
  eng._refreshDerived();
  assert.ok((eng.getComputed().rates.charcoal || 0) >= 0, 'Smelters must NEVER drain 0-stock charcoal negative');
});

// 10. 支柱 ④ 实时市场零白嫖防印钞 + 实体驻外建设（商馆/联合学社）
test('10. Pillar 4: Market blocks money printing & physical polity outposts spend capital and generate dividends', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.barter_law = true;
  eng.state.techs.river_port = true;
  eng.state.techs.city_academy = true;
  eng.state.techs.oral_tradition = true;
  eng.state.res.gold = 0;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'lumber', amount: 10 }).ok, false);

  eng.state.res.gold = 300;
  eng.state.res.lumber = 0;
  eng._refreshDerived();
  const bRes = eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'lumber', amount: 20 });
  assert.strictEqual(bRes.ok, true);
  const sRes = eng.dispatch({ type: 'market_trade', side: 'sell', resId: 'lumber', amount: 20 });
  assert.strictEqual(sRes.ok, true);
  assert.ok(eng.state.res.gold < 300, 'Buy-then-sell loop MUST strictly lose gold (0 arbitrage print leak)');

  // 实体驻外商馆修建必须扣真实建材与金币，并持续推高城邦影响力与金币产出
  eng.state.res.gold = 2000; eng.state.res.pottery_brick = 80; eng.state.res.lumber = 500; eng.state.res.bronze = 40; eng.state.res.fabric = 40;
  eng._refreshDerived();
  const goldBefore = eng.state.res.gold;
  assert.strictEqual(eng.dispatch({ type: 'build_outpost', polityId: 'river_league', outpostId: 'trade_hall' }).ok, true);
  assert.ok(eng.state.res.gold < goldBefore, 'Building trade_hall outpost must spend gold');
  assert.strictEqual(eng.dispatch({ type: 'build_outpost', polityId: 'river_league', outpostId: 'academy_hall' }).ok, true);
  eng.step(12);
  assert.ok(eng.state.polities.river_league.influence > 5, 'Built physical outposts must steadily accrue polity influence');
});

// 11. 支柱 ⑤ 三层制度、法典共振 & 四大社会阶级
test('11. Pillar 5: 3-tier governance, charter resonance combos, and 4 social classes clout/golden bonus', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.tribal_customs = true;
  eng.state.techs.barter_law = true;
  eng.state.techs.civic_classes = true;
  eng.state.techs.coinage_bank = true;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'set_regime', regimeId: 'merchant_senate' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'equip_charter', charterId: 'free_barter_port' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'equip_charter', charterId: 'standard_weights' }).ok, true);
  const comp = eng.getComputed();
  assert.ok(comp.civic.resonances.some(r => r.id === 'res_free_port'), 'Must activate res_free_port resonance');
  const sumClout = Object.values(comp.social.classes).reduce((a, c) => a + c.clout, 0);
  assert.ok(Math.abs(sumClout - 100) < 0.6, `Social classes clout must sum to ~100% (got ${sumClout})`);
  assert.strictEqual(comp.social.classes.merchant.golden, true, 'Favored merchant class with trade charters should reach golden bonus');
});

// 12. 实证样本二选一：破壁减科技墙 vs 永久入馆扩上限
test('12. Empirical specimen dual-use: breakthrough slashes tech cost & archive permanently raises knowledge cap', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.stone_tools = true;
  eng.state.techs.settlement = true;
  eng.state.techs.oral_tradition = true;
  eng.state.techs.clay_archive = true;
  eng.state.specimens.bio = 2.0;
  eng._refreshDerived();

  const kCostBefore = SIM.formulas.getTechCost(eng.state, 'farming', eng.getProfile(), eng.getComputed().civic).knowledge;
  assert.strictEqual(eng.dispatch({ type: 'specimen_breakthrough', techId: 'farming' }).ok, true);
  const kCostAfter = SIM.formulas.getTechCost(eng.state, 'farming', eng.getProfile(), eng.getComputed().civic).knowledge;
  assert.ok(kCostAfter < kCostBefore, 'Breakthrough must reduce knowledge cost');

  const capBefore = eng.getComputed().caps.knowledge;
  assert.strictEqual(eng.dispatch({ type: 'specimen_archive', domain: 'bio' }).ok, true);
  const capAfter = eng.getComputed().caps.knowledge;
  assert.ok(capAfter > capBefore, 'Archiving specimen must permanently increase knowledge cap');
});

// 13. ARPA 分期工程 1%/10%/25% & zoneStages 0/1/2 不随 era 跳级白嫖
test('13. Staged project 1%/10%/25% conservation & zoneStages never jump from era alone', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.era = 3; // 人工强行改时代但 0 建筑
  eng._refreshDerived();
  const vis0 = eng.getVisualSnapshot();
  assert.strictEqual(vis0.zoneStages.center, 0, 'Empty center MUST stay stage 0 even in Era 3');
  assert.strictEqual(vis0.zoneStages.academy, 0, 'Empty academy MUST stay stage 0 even in Era 3');

  eng.state.techs.stone_wonder_plan = true;
  eng.state.res.stone = 2000;
  eng.state.res.lumber = 2000;
  eng.state.res.pottery_brick = 200;
  eng.state.res.tools = 200;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'invest_project', projectId: 'wonder_stone', pct: 25 }).ok, true);
  assert.strictEqual(eng.state.projects.wonder_stone.pct, 25);
  assert.strictEqual(eng.getVisualSnapshot().zoneStages.wonder_stone, 1);
  assert.strictEqual(eng.getVisualSnapshot().wonderStages.stone, 1);
});

// 14. 严格无离线收益计算 (决策 5)
test('14. Decision 5: importState strictly ignores elapsed savedAt (0 offline gain)', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.step(20);
  const saved = eng.exportState();
  saved.savedAt = Date.now() - 3600 * 1000 * 12; // 12 hours ago
  const eng2 = SIM.createEngine({ skipEvolution: true });
  eng2.importState(saved);
  assert.strictEqual(eng2.state.res.food, saved.res.food, 'Offline time must grant 0 food');
  assert.strictEqual(eng2.state.simTime, saved.simTime, 'simTime must not advance on import');
});

// 15. T1 临界星火重置 + CRISPR 元成长闭环
test('15. T1 Critical Spark reset & CRISPR creep/web_mastery meta progression', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.era = 3;
  eng.state.pop = 55;
  eng.state.stats.knowledgeSpent = 180000;
  eng.state.techs.spark_ignition = true;
  eng._refreshDerived();

  const res = eng.dispatch({ type: 'prestige_reset', tierId: 'T1_CRITICAL', skipEvolution: true, nextSpeciesId: 'octigoran' });
  assert.strictEqual(res.ok, true);
  assert.ok(res.reward.embers >= 30, `Should earn >=30 embers (got ${res.reward.embers})`);
  assert.strictEqual(eng.state.prestige.resets, 1);
  assert.strictEqual(eng.state.origin.speciesId, 'octigoran');

  const buyRes = eng.dispatch({ type: 'buy_crispr', upgradeId: 'creep' });
  assert.strictEqual(buyRes.ok, true);
  assert.strictEqual(SIM.prestige.getCreepDelta(eng.state.prestige), -0.02);
});

// 16. Era 0 真核细胞与有性生殖前 0 早熟分叉、32 座地道器官（每域 4 座）、101 节点全覆盖 23 物种、且 0 跨时代数值残留
test('16. Era 0 has ZERO forks before sexual_reproduction, 32 authentic organs (4/realm), 101 nodes covering 23 species, and ZERO Era 1-3 carryover', () => {
  const eng = SIM.createEngine({ planetSeed: 777 });
  eng.state.evo.gene = 9000;
  eng.state.evo.atp = 9000;
  eng.state.evo.biomass = 9000;

  // 在达成真核细胞前，细胞期（形成细胞 -> 原核代谢/双螺旋复制酶 -> 先天防御/游动）严禁出现任何互斥分叉！
  const preEukNodes = ['lipid_vesicle', 'rna_translation', 'nucleic_replication', 'innate_immunity', 'motility'];
  for (const nid of preEukNodes) {
    assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, `No fork groups allowed before ${nid}`);
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Failed early cell node ${nid}`);
  }
  assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, 'Still zero fork groups before eukaryote');
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'kingdom_animal' }).ok, false, 'Cannot pick kingdom before eukaryote');

  // 达成真核细胞 -> 大氧化 3 节点防线 -> (O2 >= 7.5%) 有氧呼吸 -> 渡过大氧化 -> 有性生殖与减数分裂，正式开启生命大分岔（动物 / 植物 / 真菌 3 选 1）
  eng.state.evo.pop = 1400;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'eukaryote' }).ok, true);
  for (const gid of ['antioxidant_enzymes', 'peroxisome_envelope', 'phagocytosis_vesicle']) {
    assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, `Still zero fork groups before ${gid}`);
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: gid }).ok, true, `Failed GOE defense node ${gid}`);
  }
  assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, 'Still zero fork groups before sexual_reproduction');
  eng.state.evo.biosphere.oxygen = 8.0;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, true);
  eng.state.evo.completedCataclysms.great_oxidation = true;
  eng.state.evo.cataclysm = null;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'sexual_reproduction' }).ok, true);

  const uiSex = eng.getUISnapshot();
  assert.strictEqual(uiSex.evolution.availableForkGroups.length, 1, 'Exactly 1 fork group (kingdom) after sexual_reproduction');
  assert.strictEqual(uiSex.evolution.availableForkGroups[0].groupId, 'kingdom');
  assert.strictEqual(uiSex.evolution.availableForkGroups[0].options.length, 3, 'Kingdom fork must offer Animal / Plant / Fungi');
  assert.strictEqual(uiSex.evolution.routeOutlook.unlocked, true);
  assert.strictEqual(uiSex.evolution.routeOutlook.reachable.length, 23, 'All 23 species must be reachable at kingdom fork');

  // 验证 101 节点 + 32 座地道生物学器官（8 域 × 每域 4 座）+ 全覆盖 23 物种
  assert.ok(D.EVO_NODES.length >= 101, `Expected >=101 paleontological nodes, got ${D.EVO_NODES.length}`);
  assert.strictEqual(D.EVO_STRUCTURES.length, 32, 'Expected 32 3-tier authentic biological organs (8 realms × 4)');
  const realmCnt = {};
  for (const s of D.EVO_STRUCTURES) realmCnt[s.realm] = (realmCnt[s.realm] || 0) + 1;
  assert.strictEqual(Object.keys(realmCnt).length, 8);
  for (const [rm, cnt] of Object.entries(realmCnt)) {
    assert.strictEqual(cnt, 4, `Realm ${rm} must have exactly 4 organs`);
  }
  for (const sp of D.SPECIES_CATALOG) {
    const p = D.getEvolutionPathForSpecies(sp.id);
    assert.ok(p.length >= 16 && p.length <= 24, `Species ${sp.id} path length out of range: ${p.length}`);
    const last = D.EVO_NODE_BY_ID[p[p.length - 1]];
    assert.strictEqual(last && last.isLeaf && last.species, sp.id, `Species ${sp.id} must terminate at its leaf node`);
  }

  // 叠加大量 Era 0 器官与大考记录，走完智人完整古生物路线并觉醒；验证进入 Era 1 后 0 跨时代数值残留！
  eng.state.evo.structs.ribozyme_core = 8;
  eng.state.evo.structs.flagellum_cytoskeleton = 6;
  eng.state.evo.completedCataclysms = { great_oxidation: true, snowball_earth: true, cretaceous_impact: true };
  eng.state.evo.cataclysm = null;
  for (const nid of D.getEvolutionPathForSpecies('homo_sapiens')) {
    if (eng.state.evo.techs[nid]) continue;
    const nd = D.EVO_NODE_BY_ID[nid];
    eng.state.evo.gene = 250000; eng.state.evo.atp = 250000; eng.state.evo.biomass = 250000;
    if (nd && nd.minPop) eng.state.evo.pop = Math.max(eng.state.evo.pop, nd.minPop + 500);
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Human node ${nid} failed`);
  }
  if (eng.state.evo.cataclysm && eng.state.evo.cataclysm.phase === 'peak') eng.step(60);
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken', habitat: 'valley' }).ok, true);

  const direct = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens', habitat: 'valley', planetSeed: 777 });
  assert.deepStrictEqual(eng.getProfile().mods, direct.getProfile().mods, 'Era 1-3 species mods must depend strictly on final species');
  assert.deepStrictEqual(eng.getProfile().activeEffectsList, direct.getProfile().activeEffectsList, 'Era 1-3 activeEffectsList must match final species only');
});

// 17. V3.3 全部 20 项 QA 修复专项回归测试
test('17. V3.3 QA fixes: coal_basin lv3Tech, Era 0 CRISPR, civTime, iron_warehouse no steel, queue gate, cap ETA -2, slider clamp, Jump+2 monotonicity, steam boost, waste overflow & class petitions', () => {
  // 17a. P0-1: coal_basin.lv3Tech 必须指向有效科技 steam_power 并可实际升 Lv.3
  const cb = D.SURVEY_NODE_BY_ID.coal_basin;
  assert.strictEqual(cb.lv3Tech, 'steam_power');
  assert.ok(D.TECH_BY_ID[cb.lv3Tech], 'coal_basin.lv3Tech must exist in TECH_BY_ID');
  for (const nd of D.SURVEY_NODES) {
    if (nd.lv2Tech) assert.ok(D.TECH_BY_ID[nd.lv2Tech], `${nd.id}.lv2Tech ${nd.lv2Tech} must exist`);
    if (nd.lv3Tech) assert.ok(D.TECH_BY_ID[nd.lv3Tech], `${nd.id}.lv3Tech ${nd.lv3Tech} must exist`);
  }

  // 17b. P1-1: ribozyme_core 在 lipid_vesicle 后即解锁，且 P1-6 optical_glass 灰分成本 <= 35，P2-5 alluvial_grove 仅需 1 人
  assert.deepStrictEqual(D.EVO_STRUCT_BY_ID.ribozyme_core.unlockCond.nodes, ['lipid_vesicle']);
  assert.ok(D.TECH_BY_ID.optical_glass.cost.ash <= 35, `optical_glass ash cost should be <=35 (got ${D.TECH_BY_ID.optical_glass.cost.ash})`);
  assert.strictEqual(D.SURVEY_NODE_BY_ID.alluvial_grove.crewReq, 1);

  // 17c. P0-2: 二周目 Era 0 立即展示 CRISPR 商店且可当场购买 evolve！
  const ngEng = SIM.createEngine({
    planetSeed: 99,
    prestige: Object.assign(SIM.prestige.createDefaultPrestige(), { resets: 1, embers: 60 })
  });
  const ngUi = ngEng.getUISnapshot();
  assert.strictEqual(ngUi.era, 0);
  assert.strictEqual(ngUi.prestigeVisible, true, 'NG+ Era 0 must expose prestigeVisible');
  assert.ok(ngUi.crisprShop.length >= 6, 'NG+ Era 0 must expose CRISPR shop');
  assert.strictEqual(ngEng.dispatch({ type: 'buy_crispr', upgradeId: 'evolve' }).ok, true, 'buy_crispr must succeed in Era 0');
  assert.strictEqual(ngEng.state.prestige.crispr.evolve, 1);

  // 17d. P0-4: Era 0 耗时 400s 后觉醒进 Era 1，文明历法必从 第1年 第1天 春 起算！
  ngEng.step(400);
  assert.ok(ngEng.state.simTime >= 400);
  ngEng._enterEra1WithOrigin('homo_sapiens', 'valley');
  ngEng._refreshDerived();
  const y1Ui = ngEng.getUISnapshot();
  assert.strictEqual(y1Ui.year, 1, 'Era 1 must start at Year 1 regardless of Era 0 simTime');
  assert.strictEqual(y1Ui.day, 1, 'Era 1 must start at Day 1');
  assert.strictEqual(y1Ui.season, '春', 'Era 1 must start in Spring');
  assert.strictEqual(y1Ui.civTime, 0);

  // 17e. P0-5: iron_warehouse 与 treasury_bank 演化在 iron_warehouse_tech 解锁期绝不依赖尚未解锁的 steel
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.iron_smelting = true;
  eng.state.techs.iron_warehouse_tech = true;
  eng.state.techs.coinage_bank = true;
  eng._refreshDerived();
  const whCost = SIM.formulas.getBuildingCost(eng.state, 'iron_warehouse', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  const bankCost = SIM.formulas.getBuildingCost(eng.state, 'treasury_bank', eng.getProfile(), eng.getComputed().civic, eng.getComputed().social);
  assert.strictEqual(whCost.steel, undefined, 'iron_warehouse MUST NOT require steel');
  assert.strictEqual(bankCost.steel, undefined, 'treasury_bank at iron_warehouse_tech MUST NOT require steel');

  // 17f. P0-6: queue_build 严禁将未探明地形前置建筑塞入队列
  eng.state.techs.irrigation_canal = true;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'queue_build', buildingId: 'irrigation' }).ok, false, 'queue_build must reject undiscovered terrain-gated building');

  // 17g. P0-7a & P0-7b: 缺上限返回 -2，仓库降权即时截断上限，even_non_waste 将废料置 0
  eng.state.techs.settlement = true;
  eng.state.techs.pottery_kiln = true;
  eng.state.buildings.amphora_depot = 2;
  eng._refreshDerived();
  const etaBlocked = SIM.visibility.estimateEtaSeconds(eng.state, { stone: 999999 }, { stone: 10 }, eng.getComputed().caps);
  assert.strictEqual(etaBlocked, -2, 'estimateEtaSeconds must return -2 when cost exceeds cap');
  eng.state.res.stone = eng.getComputed().caps.stone;
  assert.strictEqual(eng.dispatch({ type: 'set_warehouse_alloc', resId: 'stone', weight: 0 }).ok, true);
  assert.ok(eng.state.res.stone <= eng.getComputed().caps.stone + 1e-6, 'Lowering warehouse slider must immediately clamp res <= cap');
  assert.strictEqual(eng.dispatch({ type: 'set_warehouse_alloc', reset: 'even_non_waste' }).ok, true);
  assert.strictEqual(eng.getComputed().storagePool.allocWeights.ash, 0, 'even_non_waste must set waste weight to 0');
  assert.strictEqual(eng.getComputed().storagePool.allocWeights.stone, 2, 'even_non_waste must set bulk weight to 2');

  // 17h. P1-5b: 全 10 处地形节点 Jump +2 绝不出现反向倒挂（任何单项不低于单升一级）
  for (const nd of D.SURVEY_NODES) {
    for (const [from, mid, to] of [[0, 1, 2], [1, 2, 3]]) {
      const c1 = D.getSurveyUpgradeCost(nd, from, mid);
      const cj = D.getSurveyUpgradeCost(nd, from, to);
      for (const [k, v] of Object.entries(c1)) {
        assert.ok((cj[k] || 0) >= v, `Jump ${from}->${to} on ${nd.id} undercut single-step cost for ${k}: ${cj[k]} < ${v}`);
      }
    }
  }

  // 17i. P2-3: 废料爆仓扣完整度与生态；蒸汽机有煤时直接拉升高炉炼铁与印刷坊科研！
  eng.state.techs.oral_tradition = true;
  eng.state.techs.bronze_smelting = true;
  eng.state.techs.steel_crucible = true;
  eng.state.techs.steam_power = true;
  eng.state.techs.printing_press = true;
  eng.state.techs.slag_cement = true;
  eng.state.buildings.blast_furnace = 2;
  eng.state.buildings.printing_hall = 2;
  eng.state.jobs.smelter = 4;
  eng.state.jobs.scholar = 4;
  eng.state.res.lumber = 200; eng.state.res.iron_ore = 300; eng.state.res.charcoal = 300; eng.state.res.coal = 300; eng.state.res.iron = 100; eng.state.res.slag = 0;
  eng._refreshDerived();
  const baseIronRate = eng.getComputed().rates.iron;
  const baseKnowRate = eng.getComputed().rates.knowledge;
  const baseWebInt = eng.getComputed().web.integrity;
  const baseHydroDelta = eng.getComputed().ecoDelta.hydro;

  eng.state.buildings.steam_engine = 2;
  eng._refreshDerived();
  assert.ok(eng.getComputed().mechPower.steam >= 14.5, '2 steam engines with coal must yield ~15 mech power');
  assert.ok(eng.getComputed().rates.iron > baseIronRate * 1.25, 'Steam engines must directly boost blast furnace iron output');
  assert.ok(eng.getComputed().rates.knowledge > baseKnowRate * 1.08, `Steam engines must directly boost printing hall knowledge output (${baseKnowRate} -> ${eng.getComputed().rates.knowledge})`);

  eng.state.res.slag = eng.getComputed().caps.slag; // 100% full slag
  eng._refreshDerived();
  assert.strictEqual(eng.getComputed().web.wasteOverflow.slag, true, 'Full slag must trigger wasteOverflow.slag');
  assert.ok(eng.getComputed().web.integrity < baseWebInt, 'Waste overflow must reduce industrial web integrity');
  assert.ok(eng.getComputed().ecoDelta.hydro < baseHydroDelta - 0.15, 'Slag overflow must drain hydro ecology');

  // 17j. P2-4: 阶级请愿在满意 <55% 且话语 ≥16% 时真实蓄压并弹出请愿事件
  const petEng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  petEng.state.techs.tribal_customs = true;
  petEng.state.techs.civic_classes = true;
  petEng.state.techs.coinage_bank = true;
  petEng.state.taxRate = 35; // 重税压低劳工与市民满意 < 55
  petEng.state.pop = 12;
  petEng.state.jobs.farmer = 8;
  petEng.state.eco.biomass = 30; // 红区重压劳工
  petEng.state.petitionCooldown = 0;
  petEng._refreshDerived();
  const laborCls = petEng.getComputed().social.classes.labor;
  assert.strictEqual(laborCls.tense, true, `Labor class should be tense under 35% tax + red biomass (app=${laborCls.approval}, clout=${laborCls.clout})`);
  petEng.step(55);
  assert.ok(petEng.state.activeEvent && petEng.state.activeEvent.classId, 'Sustained tense class must fire a real class petition activeEvent');
});

// 18. V3.4 Era 0 古生物时间轴单调性、formatAgeMa 零 100× 错标、极地地衣/寒带智人免疫、欠甲穿透与急救点击
test('18. V3.4 Era 0: formatAgeMa accuracy, monotonic ageMa across 23 paths, fungi_lichen/borealis ice immunity, under-armor breach & free rescue click', () => {
  assert.strictEqual(D.formatAgeMa(20), '2000 万年前');
  assert.strictEqual(D.formatAgeMa(0.3), '30 万年前');
  assert.strictEqual(D.formatAgeMa(3800), '38 亿年前');
  assert.strictEqual(D.formatAgeMa(2150), '21.5 亿年前');
  assert.strictEqual(/\.00 万年前|\.\d00 万年前/.test(D.formatAgeMa(20)), false);

  for (const sp of D.SPECIES_CATALOG) {
    const p = D.getEvolutionPathForSpecies(sp.id);
    let prevAge = Infinity;
    for (const nid of p) {
      const nd = D.EVO_NODE_BY_ID[nid];
      assert.ok(nd && typeof nd.ageMa === 'number', `Node ${nid} must define numeric ageMa`);
      assert.ok(nd.ageMa <= prevAge, `Non-monotonic ageMa on ${sp.id}: ${nid} (${nd.ageMa}) > prev (${prevAge})`);
      prevAge = nd.ageMa;
    }
  }

  // fungi_lichen 彻底免疫雪球地球 + leaf_homo_borealis 不再携带不可达死词条 snow_immune
  const lichenSnow = SIM.formulas.getEvoCataclysmProfile('snowball_earth', { techs: { kingdom_fungi: true, fungi_lichen: true }, biosphere: { globalTempC: -32 } });
  assert.strictEqual(lichenSnow.immune, true, 'fungi_lichen must grant full ice-age immunity');
  assert.strictEqual(lichenSnow.dmgMult, 0);
  const borNode = D.EVO_NODE_BY_ID.leaf_homo_borealis;
  assert.strictEqual(borNode.effects.snow_immune, undefined, 'leaf_homo_borealis must NOT carry unreachable snow_immune');
  assert.ok(borNode.effects.cap_all > 1.0 && borNode.effects.global > 1.0, 'leaf_homo_borealis must have live Era 0 effects');

  // 0 护甲欠甲穿透倍率 > 1.8× 满甲，且血包归零开启免耗前置应急催化抢救
  const eng = SIM.createEngine({ planetSeed: 55 });
  eng.state.evo.techs = { lipid_vesicle: true, rna_translation: true, nucleic_replication: true, innate_immunity: true, motility: true, eukaryote: true, sexual_reproduction: true, kingdom_animal: true, multicellular: true, mol_cephalopod: true };
  eng.state.evo.unlockedRes = { gene: true, atp: true, biomass: true };
  eng.state.evo.cataclysm = { id: 'snowball_earth', phase: 'peak', elapsed: 30, totalSec: 80 };
  eng.state.evo.biosphere.globalTempC = -28;
  eng.state.evo.gene = 0; // 故意 0 前置遗传物质
  eng.state.evo.atp = 0;  // 血包归零！
  const st0Armor = SIM.formulas.computeEvoStats(eng.state);
  assert.strictEqual(st0Armor.rescueActive, true, 'Depleted ATP in Snowball peak must activate emergency rescue');
  assert.strictEqual(st0Armor.rescueTargetRes, 'atp');
  const uiRescue = eng.getUISnapshot().evolution.clicks;
  assert.strictEqual(uiRescue.atpRescue, true);
  assert.strictEqual(uiRescue.atpCost, 0, 'Emergency rescue ATP click must cost 0 gene');
  assert.strictEqual(uiRescue.atpCan, true, 'Emergency rescue ATP click must be enabled even with 0 gene');
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'atp' }).ok, true, 'Emergency rescue ATP click must succeed with 0 gene');
  assert.ok(eng.state.evo.atp >= 4, 'Emergency rescue click must grant meaningful ATP rescue packet');

  // 验证 0 护甲比满护甲承受更惨烈抽血
  eng.state.evo.atp = 100;
  const drain0 = SIM.formulas.computeEvoStats(eng.state).peakDrains.atp;
  eng.state.evo.structs.sea_pressure_armor = 5;
  const drainArmored = SIM.formulas.computeEvoStats(eng.state).peakDrains.atp;
  assert.ok(drain0 > drainArmored * 2.5, `Under-armor breach must make 0-armor drain >> armored drain (${drain0} vs ${drainArmored})`);
});

// 19. V3.4 全数据前置闭环、零死修饰符、零悬空引用与市场风向零剧透审计
test('19. V3.4 Data Integrity: Transitive prerequisite closure, 0 dead modifiers, 0 arachnid swarm bug & market shift gating', () => {
  assert.strictEqual(D.getCladeRuleId('arachnid'), 'standard', 'arachnid must NOT be misclassified as insectoid_swarm');
  assert.strictEqual(D.getCladeRuleId('antid'), 'insectoid_swarm');

  // 检查全部 65 项科技的前置存在、同/低时代、无环且成本资源均存在
  for (const tk of D.TECHS) {
    for (const pid of (tk.prereqs || [])) {
      const p = D.TECH_BY_ID[pid];
      assert.ok(p, `Tech ${tk.id} prereq ${pid} missing`);
      assert.ok(p.era <= tk.era, `Tech ${tk.id} (Era ${tk.era}) depends on future tech ${pid} (Era ${p.era})`);
    }
    for (const rk of Object.keys(tk.cost || {})) {
      assert.ok(D.BASE_RES_BY_ID[rk] || D.CRAFT_RES_BY_ID[rk], `Tech ${tk.id} unknown cost res ${rk}`);
    }
  }
  // 检查全部 38 座建筑的 unlockTech、reqSurveyNode 与成本资源有效
  for (const bld of D.BUILDINGS) {
    if (bld.unlockTech) assert.ok(D.TECH_BY_ID[bld.unlockTech], `Building ${bld.id} missing unlockTech ${bld.unlockTech}`);
    if (bld.reqSurveyNode) assert.ok(D.SURVEY_NODE_BY_ID[bld.reqSurveyNode], `Building ${bld.id} missing survey node ${bld.reqSurveyNode}`);
  }
  // 检查铜矿 Lv.3 科技修复为 iron_smelting
  assert.strictEqual(D.SURVEY_NODE_BY_ID.copper_vein.lv3Tech, 'iron_smelting');
  // 检查全部物种无死修饰符（spoilageMult / raidWarnMult / queueSpeedMult 必须彻底绝迹）
  const deadKeys = new Set(['spoilageMult', 'raidWarnMult', 'queueSpeedMult']);
  for (const sp of D.SPECIES_CATALOG) {
    for (const k of Object.keys(sp.mods || {})) {
      assert.strictEqual(deadKeys.has(k), false, `Species ${sp.id} still carries dead modifier ${k}`);
    }
  }
  // 检查全部 MARKET_SHIFTS 均指向有 basePrice 的基础资源且具备解锁门控
  for (const ms of D.MARKET_SHIFTS) {
    const r = D.BASE_RES_BY_ID[ms.res];
    assert.ok(r && r.basePrice > 0, `Market shift ${ms.id} targets non-market resource ${ms.res}`);
    if (ms.unlockTech) assert.ok(D.TECH_BY_ID[ms.unlockTech], `Market shift ${ms.id} unknown unlockTech ${ms.unlockTech}`);
  }
  // 检查所有 POLITIES.unifyMods 无死修饰符
  for (const p of D.POLITIES) {
    for (const k of Object.keys(p.unifyMods || {})) {
      assert.strictEqual(deadKeys.has(k), false, `Polity ${p.id} dead unifyMod ${k}`);
    }
  }
});

// 20. V3.4 经济守恒与输入加固：0% 税率、挑战中途锁定、蒸汽连续耗煤守恒、精制软库容、市场空间预截断与跨风向反套利
test('20. V3.4 Conservation & Hardening: tax=0%, mid-run challenge lock, continuous steam coal, craft caps, pre-discovery market block & cross-shift anti-arbitrage', () => {
  // 20a. 挑战锁定：Era 0 step=0 允许设置，推进首步或 Era 1+ 严禁修改
  const cEng = SIM.createEngine({ planetSeed: 12 });
  assert.strictEqual(cEng.dispatch({ type: 'set_challenges', challenges: { harsh_ecology: true } }).ok, true);
  assert.strictEqual(cEng.state.challenges.harsh_ecology, true);
  cEng.state.evo.gene = 500;
  assert.strictEqual(cEng.dispatch({ type: 'evo_node', nodeId: 'lipid_vesicle' }).ok, true);
  assert.strictEqual(cEng.dispatch({ type: 'set_challenges', challenges: { harsh_ecology: false } }).ok, false, 'set_challenges MUST be blocked after step > 0');

  // 20b. 税率 = 0% 在引擎、公式、UI 全面保真，不再回弹 15%
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.tribal_customs = true;
  eng.state.techs.civic_classes = true;
  eng.state.techs.coinage_bank = true;
  assert.strictEqual(eng.dispatch({ type: 'set_challenges', challenges: { no_market_buy: true } }).ok, false, 'set_challenges MUST be blocked in Era 1+');
  assert.strictEqual(eng.dispatch({ type: 'set_tax', rate: 0 }).ok, true);
  assert.strictEqual(eng.state.taxRate, 0);
  assert.strictEqual(eng.getUISnapshot().governance.taxRate, 0, 'UI must report exact 0% taxRate');

  // 20c. clamp(NaN) 与 NaN/负值输入防护
  assert.strictEqual(SIM.formulas.clamp(NaN, 0, 10), 0);
  assert.strictEqual(eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'lumber', amount: -5 }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'lumber', amount: NaN }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'craft', craftId: 'tools', amount: -2 }).ok, false);

  // 20d. 蒸汽机连续耗煤守恒：10 座蒸汽机仅有 0.51 煤/0 产时严禁满额发电！
  eng.state.techs.steam_power = true;
  eng.state.techs.coal_mining = true;
  eng.state.buildings.steam_engine = 10;
  eng.state.res.coal = 0.51;
  eng._refreshDerived();
  const full10 = 10 * 7.5;
  assert.ok(eng.getComputed().mechPower.steam < full10 * 0.25, `0.51 coal must NOT power 10 steam engines at 100% (got ${eng.getComputed().mechPower.steam}/${full10})`);

  // 20e. 100% 产业网完整度与废料满溢互斥（绝不出现 100% 且 wasteOverflow）
  eng.state.techs.pottery_kiln = true;
  eng.state.techs.bronze_smelting = true;
  eng.state.techs.slag_cement = true;
  eng.state.techs.retort_kiln = true;
  eng.state.techs.optical_glass = true;
  eng.state.processRoutes.masonry_proc = 'slag_cement_route';
  eng.state.processRoutes.agri_proc = 'ash_rotation';
  eng.state.processRoutes.charcoal_proc = 'retort_charcoal';
  eng.state.processRoutes.port_glass_proc = 'optical_closed_loop';
  eng._refreshDerived();
  eng.state.res.ash = eng.getComputed().caps.ash;
  eng._refreshDerived();
  assert.strictEqual(eng.getComputed().web.wasteOverflow.ash, true);
  assert.ok(eng.getComputed().web.integrity < 100, `Waste overflow MUST force web.integrity < 100 (got ${eng.getComputed().web.integrity})`);

  // 20f. 精制软库容拦截手动爆搓与自动超限
  eng.state.techs.stone_tools = true;
  eng.state.res.lumber = 5000;
  eng.state.res.stone = 5000;
  eng._refreshDerived();
  const toolCap = eng.getComputed().craftCaps.tools;
  assert.ok(toolCap >= 200 && toolCap < 10000);
  eng.state.res.tools = toolCap;
  assert.strictEqual(eng.dispatch({ type: 'craft', craftId: 'tools', amount: 1 }).ok, false, 'Manual craft must stop at craftCap');

  // 20g. 市场先截断库容再扣金 + 未探明铜/煤矿脉禁买 + 跨风向低买高卖零套利
  eng.state.techs.barter_law = true;
  eng.state.techs.copper_mining = true;
  eng.state.res.gold = 5000;
  assert.strictEqual(eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'copper', amount: 5 }).ok, false, 'Cannot buy copper before discovering copper_vein');
  eng.state.res.lumber = eng.getComputed().caps.lumber - 2;
  const gPre = eng.state.res.gold;
  assert.strictEqual(eng.dispatch({ type: 'market_trade', side: 'buy', resId: 'lumber', amount: 20 }).ok, true);
  const gSpent = gPre - eng.state.res.gold;
  const lumBuy = eng.getComputed().prices.lumber.buy;
  assert.ok(gSpent <= Math.ceil(lumBuy * 2) + 0.01, `Market buy near cap must only charge for 2 clamped units (spent ${gSpent}, ceil(2*buy)=${Math.ceil(lumBuy * 2)})`);

  // 跨风向无套利：在平时买 10 份，在最高风向(1.38×)卖出，仍严禁净赚金币！
  eng.state.marketShift = null;
  eng._refreshDerived();
  const normalBuy = eng.getComputed().prices.stone.buy;
  eng.state.marketShift = { id: 'stone_boom', ttl: 120 };
  eng._refreshDerived();
  const boomSell = eng.getComputed().prices.stone.sell;
  assert.ok(boomSell < normalBuy, `Cross-shift arbitrage leak! boomSell (${boomSell}) >= normalBuy (${normalBuy})`);
});

// 21. V3.4 玩法打磨：40 枚标本馆藏封顶、0 卫士禁快掠、可并入隐买断、-3 未探明 ETA、真菌开局堆肥、新生儿闲置
test('21. V3.4 Gameplay Polish: 40-specimen cap, 0-guard raid block, canUnify hides buyout, -3 survey ETA, slag_roadbed, fungi start & idle newborns', () => {
  const fEng = SIM.createEngine({ skipEvolution: true, speciesId: 'mycelial' });
  assert.strictEqual(fEng.state.jobs.lumberjack, 1, 'Fungi Era 1 must start with 1 lumberjack (compost)');
  assert.strictEqual(fEng.state.jobs.farmer, 0, 'Fungi Era 1 must start with 0 farmers');

  // 新生儿在粮食非负时默认归闲置
  const hEng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  hEng.state.techs.settlement = true;
  hEng.state.buildings.hut = 2;
  hEng.state.res.food = 100;
  hEng.state.pop = 1;
  hEng.state.jobs.farmer = 1;
  hEng.state.popProgress = 0.99;
  hEng._refreshDerived();
  hEng.step(2);
  assert.strictEqual(hEng.state.pop, 2);
  assert.strictEqual(SIM.formulas.getUnemployedPop(hEng.state), 1, 'Newborn when food net >= 0 must default to idle unemployed');

  // 40 枚标本总馆藏封顶 + 阶梯收益 (+45 / +20)
  hEng.state.techs.clay_archive = true;
  hEng.state.archivedSpecimens = { bio: 16, geo: 23, eng: 0, soc: 0 }; // 39 archived
  hEng.state.specimens.eng = 5;
  hEng._refreshDerived();
  const cap39 = hEng.getComputed().caps.knowledge;
  assert.strictEqual(hEng.dispatch({ type: 'specimen_archive', domain: 'eng' }).ok, true);
  assert.strictEqual(hEng.getComputed().caps.knowledge - cap39, 20, '40th archived specimen must grant +20 knowledge cap');
  assert.strictEqual(hEng.dispatch({ type: 'specimen_archive', domain: 'eng' }).ok, false, '41st archived specimen MUST be rejected at 40 cap');
  assert.strictEqual(hEng.getUISnapshot().specimens[0].archiveCapReached, true);

  // 0 卫士禁快掠 + 可和平并入时隐藏买断 + 建筑未探明地形返回 eta === -3
  hEng.state.techs.barter_law = true;
  hEng.state.techs.river_port = true;
  hEng.state.techs.corridor_hegemony = true;
  hEng.state.techs.irrigation_canal = true;
  hEng.state.jobs.soldier = 0;
  hEng.state.res.gold = 99999;
  hEng.state.polities.river_league.influence = 100;
  hEng._refreshDerived();
  const ui21 = hEng.getUISnapshot();
  const rl = ui21.trade.polities.find(p => p.id === 'river_league');
  assert.strictEqual(rl.canRaid, false, '0 guards must set canRaid = false');
  assert.strictEqual(hEng.dispatch({ type: 'launch_raid', polityId: 'river_league' }).ok, false, 'launch_raid with 0 guards MUST fail');
  assert.strictEqual(rl.canUnify, true);
  assert.strictEqual(rl.canBuyout, false, 'canBuyout must be hidden when canUnify is true');
  const irr = ui21.buildings.find(b => b.id === 'irrigation');
  assert.strictEqual(irr.eta, -3, 'Undiscovered survey-gated building must report eta === -3');

  // optical_closed_loop 不再倒退仓库容量，且 Era 2 slag_roadbed 可闭合早期矿渣
  const tarRoute = D.PROCESS_SLOT_BY_ID.port_glass_proc.routes.find(r => r.id === 'tar_waterproof');
  const optRoute = D.PROCESS_SLOT_BY_ID.port_glass_proc.routes.find(r => r.id === 'optical_closed_loop');
  assert.ok(optRoute.capBonus >= tarRoute.capBonus, 'optical_closed_loop must preserve/exceed tar_waterproof capBonus');
  assert.ok(D.PROCESS_SLOT_BY_ID.masonry_proc.routes.some(r => r.id === 'slag_roadbed'), 'Era 2 slag_roadbed route must exist');
});

// 22. V3.4 视觉/音效契约与星火重置元成长（academy zoneEraStyle、layer 映射、音效区分、lifetimeEmbers 护航、Run1 0★ 防白嫖）
test('22. V3.4 Contracts & Prestige: academy era style, layer mapping, audio events, lifetimeEmbers protection & Run-1 no_ember_prod guard', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.city_academy = true;
  eng.state.techs.bronze_era = true;
  eng.state.era = 2;
  eng._refreshDerived();
  const vis = eng.getVisualSnapshot();
  assert.strictEqual(vis.zoneEraStyle.academy, 1, '0-built academy MUST stay zoneEraStyle=1');
  assert.strictEqual(vis.layer, 'L2');

  // 音效事件区分测试
  eng.drainAudioEvents();
  eng.state.techs.tribal_customs = true;
  eng.state.techs.civic_classes = true;
  eng.state.res.lumber = 500; eng.state.res.stone = 500; eng.state.res.tools = 50;
  eng.dispatch({ type: 'set_regime', regimeId: 'rational_republic' });
  eng.dispatch({ type: 'upgrade_node', nodeId: 'alluvial_grove', targetLevel: 1 });
  const events = eng.drainAudioEvents().map(ev => ev.type);
  assert.ok(events.includes('regime_changed'), 'set_regime must emit regime_changed audio event');
  assert.ok(events.includes('survey_upgraded'), 'upgrade_node must emit survey_upgraded audio event');

  // Run 1 no_ember_prod 计 0★，Run 2 计 1★
  assert.strictEqual(SIM.prestige.countChallengeStars({ no_ember_prod: true }, { resets: 0 }), 0, 'Run 1 no_ember_prod must grant 0 stars');
  assert.strictEqual(SIM.prestige.countChallengeStars({ no_ember_prod: true }, { resets: 1 }), 1, 'Run 2 no_ember_prod must grant 1 star');

  // lifetimeEmbers 70/30 护航：花完余烬买 CRISPR 不会把全局产量打回 1.0×！
  const p = Object.assign(SIM.prestige.createDefaultPrestige(), { resets: 1, embers: 50, lifetimeEmbers: 50, masteryPct: 20 });
  const multBefore = SIM.prestige.getGlobalMult(p, {});
  const pSpent = SIM.prestige.buyCrisprUpgrade(p, 'creep').prestige;
  const multAfter = SIM.prestige.getGlobalMult(pSpent, {});
  assert.ok(multAfter > multBefore * 0.90, `Buying CRISPR must retain most ember bonus via lifetimeEmbers (${multBefore.toFixed(3)} -> ${multAfter.toFixed(3)})`);
});

console.log(`\nResult: ${passed}/${passed + failed} passed.`);
process.exit(failed > 0 ? 1 : 0);
