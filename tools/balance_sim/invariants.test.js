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

// 3. Era 0 完整史前演化：5 资源守恒、3 阶构造固化、6 场灭绝危机与变体、3 基因通道、终阶物种觉醒
test('3. Era 0 full prehistoric loop: 5-res click conservation, 3-tier solidification, crises & variants, gene bounds, awakening', () => {
  const eng = SIM.createEngine({ planetSeed: 42 });
  assert.strictEqual(eng.state.era, 0);
  const ui0 = eng.getUISnapshot();
  assert.strictEqual(ui0.era, 0);
  assert.strictEqual(ui0.resources.length, 0);
  assert.strictEqual(ui0.buildings.length, 0);
  assert.strictEqual(ui0.techsAvailable.length, 0);
  assert.deepStrictEqual(ui0.evolution.resources.map(r => r.id), ['rna', 'dna'], 'Only RNA & DNA unlocked at t=0');
  assert.deepStrictEqual(ui0.evolution.activeStructs.map(s => s.id), ['membrane'], 'Only membrane unlocked at t=0');
  assert.strictEqual(ui0.evolution.availableForkGroups.length, 0, 'Zero forks at t=0');
  assert.strictEqual(ui0.evolution.routeOutlook.unlocked, false, 'Route outlook hidden before eukaryote');
  assert.strictEqual(eng.getVisualSnapshot().layer, 'L0');

  // 严格点击守恒：无 RNA 时 DNA 不可白嫖；未解锁 protein/biomass 时点击拒绝
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'dna' }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'protein' }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'biomass' }).ok, false);
  for (let i = 0; i < 4; i++) eng.dispatch({ type: 'evo_click', target: 'rna' });
  const rnaBefore = eng.state.evo.rna;
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'dna' }).ok, true);
  assert.ok(Math.abs((rnaBefore - eng.state.evo.rna) - 2) < 1e-6, 'DNA click must strictly consume 2 RNA');

  // 解锁细胞期节点，验证蛋白质/ATP 解锁、大氧化危机触发、基因通道严格上限
  eng.state.evo.rna = 5000; eng.state.evo.dna = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'lipid_vesicle' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'rna_translation' }).ok, true);
  assert.strictEqual(eng.state.evo.unlockedRes.protein, true, 'rna_translation unlocks protein');

  // 蛋白质手点严格消耗 1.5 RNA
  const rnaPreProt = eng.state.evo.rna;
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'protein' }).ok, true);
  assert.ok(Math.abs((rnaPreProt - eng.state.evo.rna) - 1.5) < 1e-6, 'Protein click must consume 1.5 RNA');

  // 核糖体提供 1 基因点，基因分配不得超总点数
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'ribosome' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_gene', channelId: 'replication', delta: 1 }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_gene', channelId: 'synthesis', delta: 1 }).ok, false, 'Cannot exceed total gene points');

  eng.state.evo.protein = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'nucleic_replication' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'innate_immunity' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'motility' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'eukaryote' }).ok, true);
  assert.strictEqual(eng.state.evo.activeCrisis, 'oxidation', 'eukaryote must trigger oxidation crisis');
  // 氧气危机未完成有氧呼吸前不可渡过
  assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, false);
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'aerobic_respiration' }).ok, true);
  assert.strictEqual(eng.state.evo.unlockedRes.atp, true, 'aerobic_respiration unlocks ATP');
  eng.state.evo.atp = 5000;
  assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, true);
  assert.strictEqual(eng.state.evo.resolvedCrises.oxidation, true);

  // 走章鱼族路线，验证 3 阶构造跃迁与前代核糖体固化保留
  const octPath = D.getEvolutionPathForSpecies('octigoran');
  for (const nid of octPath) {
    if (eng.state.evo.techs[nid]) continue;
    eng.state.evo.rna = 5000; eng.state.evo.dna = 5000; eng.state.evo.protein = 5000; eng.state.evo.atp = 5000; eng.state.evo.biomass = 5000;
    while (eng.state.evo.activeCrisis) {
      assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, true);
    }
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Octigoran node ${nid} failed`);
  }
  while (eng.state.evo.activeCrisis) {
    eng.state.evo.rna = 5000; eng.state.evo.dna = 5000; eng.state.evo.protein = 5000; eng.state.evo.atp = 5000; eng.state.evo.biomass = 5000;
    assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, true);
  }
  const uiLeaf = eng.getUISnapshot();
  assert.strictEqual(uiLeaf.evolution.tierInfo.realm, 'animal_sea', 'Octigoran must reach Tier 3 animal_sea');
  assert.ok(uiLeaf.evolution.solidifiedStructs.some(s => s.id === 'ribosome' && s.count === 1), 'Prior Tier 1 ribosome must stay solidified');
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken' }).ok, true);
  assert.strictEqual(eng.state.era, 1);
  assert.strictEqual(eng.state.origin.speciesId, 'octigoran');
  assert.ok(eng.state.origin.planetAffixId, 'Planet geological affix assigned');

  // 验证小行星危机路线专属变体：真菌生物质 +30% vs 翼龙全产出 -55%
  const fungiImpact = SIM.formulas.getEvoCrisisDef('impact', { techs: { kingdom_fungi: true } });
  const pteroImpact = SIM.formulas.getEvoCrisisDef('impact', { techs: { kingdom_animal: true, sau_pterosaur: true } });
  assert.strictEqual(fungiImpact.penaltyRates.biomass, 1.30, 'Fungi gets +30% biomass feast during impact');
  assert.strictEqual(pteroImpact.penaltyRates.atp, 0.45, 'Pterosaur suffers -55% penalty during impact');
});

// 4. Era 1 第 1 秒严格零剧透
test('4. Era 1 Day-1 strict 2A zero-spoiler (no Era 2/3 leaks, no premature classes/ecology/trade)', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  const ui = eng.getUISnapshot();
  assert.strictEqual(ui.era, 1);
  assert.ok(ui.techsAvailable.every(t => t.era === 1));
  assert.ok(ui.buildings.every(b => b.era === 1));
  assert.strictEqual(ui.ecology.unlocked, false);
  assert.strictEqual(ui.trade.unlocked, false);
  assert.strictEqual(ui.governance.unlocked, false);
  assert.strictEqual(ui.projects.length, 0);
});

// 5. 水栖 5 族零明火/零陆地禁用词
test('5. All 5 aquatic species pass zero banned-word audit across UI & trait profiles', () => {
  const banned = /明火|篝火|炭火|柴火|农田|伐木|陆地/;
  for (const spId of ['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']) {
    const eng = SIM.createEngine({ skipEvolution: true, speciesId: spId });
    for (const tk of D.TECHS) eng.state.techs[tk.id] = true;
    eng.state.era = 3;
    eng._refreshDerived();
    const ui = eng.getUISnapshot();
    const text = [
      ui.eraName, ui.season, ui.weather,
      ...ui.origin.effects.map(e => e.name + e.desc),
      ...ui.resources.map(r => r.name),
      ...ui.craftResources.map(r => r.name),
      ...ui.buildings.map(b => b.name),
      ...ui.jobs.map(j => j.name),
      ...ui.survey.nodes.map(n => n.name),
      ...ui.governance.regimes.map(r => r.name),
      ...ui.governance.classes.map(c => c.name),
      ...ui.projects.map(p => p.name)
    ].join(' | ');
    const m = text.match(banned);
    assert.strictEqual(m, null, `Aquatic species ${spId} leaked banned word: ${m && m[0]}`);
  }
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

// 7. 支柱 ① 地貌勘探与粗放/精采切换
test('7. Pillar 1: Survey expedition discovers new nodes & precision mode yields byproducts/specimens', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.hunting_craft = true;
  eng.state.techs.quarrying = true;
  eng.state.techs.pottery_kiln = true;
  eng._refreshDerived();
  assert.strictEqual(eng.dispatch({ type: 'set_node_mode', nodeId: 'flint_outcrop', mode: 'precision' }).ok, true);
  const compPrec = eng.getComputed();
  assert.ok((compPrec.rates.clay || 0) > 0, 'Precision flint outcrop must yield clay');
  assert.ok(compPrec.specimenRates.geo > 0, 'Precision node must yield geo specimen rate');

  assert.strictEqual(eng.dispatch({ type: 'survey_expedition' }).ok, true);
  eng.step(40);
  assert.ok(eng.state.discoveredNodes.length >= 3, 'Survey expedition should discover a new node');
});

// 8. 支柱 ② 物理仓容池 (m³) 零和动态倾斜守恒
test('8. Pillar 2: Bulk physical volume pool (m³) strictly conserves total volume across presets & pins', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.settlement = true;
  eng.state.buildings.cellar = 3;
  eng._refreshDerived();
  const bal = eng.getComputed();
  const foodCapBal = bal.caps.food;
  const stoneCapBal = bal.caps.stone;

  eng.dispatch({ type: 'set_storage_preset', presetId: 'build_surge' });
  const surge = eng.getComputed();
  assert.strictEqual(surge.storagePool.totalBulkVol, bal.storagePool.totalBulkVol, 'Total m³ pool must remain conserved');
  assert.ok(surge.caps.stone > stoneCapBal, 'build_surge must expand stone cap');
  assert.ok(surge.caps.food < foodCapBal, 'build_surge must tighten food cap (real trade-off!)');

  // 钉选粮食立刻反推粮食上限
  eng.dispatch({ type: 'toggle_pin_resource', resId: 'food' });
  assert.ok(eng.getComputed().caps.food > surge.caps.food, 'Pinning food must raise its m³ allocation');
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

// 10. 支柱 ④ 实时市场零白嫖防印钞 + 商帮契约严格交货
test('10. Pillar 4: Market strictly blocks money printing (sell < buy) & zero-gold buying', () => {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
  eng.state.techs.barter_law = true;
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
  assert.strictEqual(SIM.prestige.getCreepDelta(eng.state.prestige), -0.015);
});

// 16. Era 0 真核细胞前 0 早熟分叉、97 节点全覆盖 23 物种、且 Era 0 任何节点/危机/基因/动量均不向 Era 1–3 附加跨时代加成
test('16. Era 0 has ZERO forks before eukaryote, covers all 23 species in 97 nodes, and grants ZERO Era 1-3 carryover', () => {
  const eng = SIM.createEngine({ planetSeed: 777 });
  eng.state.evo.rna = 9000;
  eng.state.evo.dna = 9000;
  eng.state.evo.protein = 9000;
  eng.state.evo.atp = 9000;
  eng.state.evo.biomass = 9000;

  // 在达成真核细胞前，细胞期（形成细胞 -> 合成蛋白质/DNA复制 -> 免疫/游动）严禁出现任何互斥分叉！
  const preEukNodes = ['lipid_vesicle', 'rna_translation', 'nucleic_replication', 'innate_immunity', 'motility'];
  for (const nid of preEukNodes) {
    assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, `No fork groups allowed before ${nid}`);
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Failed early cell node ${nid}`);
  }
  assert.strictEqual(eng.getUISnapshot().evolution.availableForkGroups.length, 0, 'Still zero fork groups before eukaryote');
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'kingdom_animal' }).ok, false, 'Cannot pick kingdom before eukaryote');

  // 达成真核细胞后，正式开启生命大分岔（动物 / 植物 / 真菌 3 选 1）与演化前瞻
  assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: 'eukaryote' }).ok, true);
  const uiEuk = eng.getUISnapshot();
  assert.strictEqual(uiEuk.evolution.availableForkGroups.length, 1, 'Exactly 1 fork group (kingdom) after eukaryote');
  assert.strictEqual(uiEuk.evolution.availableForkGroups[0].groupId, 'kingdom');
  assert.strictEqual(uiEuk.evolution.availableForkGroups[0].options.length, 3, 'Kingdom fork must offer Animal / Plant / Fungi');
  assert.strictEqual(uiEuk.evolution.routeOutlook.unlocked, true);
  assert.strictEqual(uiEuk.evolution.routeOutlook.reachable.length, 23, 'All 23 species must be reachable at kingdom fork');

  // 验证 97 个古生物节点全覆盖全部 23 物种（每条路径 13~18 步且以 isLeaf 收尾）
  assert.ok(D.EVO_NODES.length >= 95, `Expected >=95 paleontological nodes, got ${D.EVO_NODES.length}`);
  assert.strictEqual(D.EVO_STRUCTURES.length, 40, 'Expected 40 3-tier multi-realm structures');
  for (const sp of D.SPECIES_CATALOG) {
    const p = D.getEvolutionPathForSpecies(sp.id);
    assert.ok(p.length >= 12 && p.length <= 20, `Species ${sp.id} path length out of range: ${p.length}`);
    const last = D.EVO_NODE_BY_ID[p[p.length - 1]];
    assert.strictEqual(last && last.isLeaf && last.species, sp.id, `Species ${sp.id} must terminate at its leaf node`);
  }

  // 叠加大量 Era 0 基因点、危机奖励与生态动量，走完智人完整古生物路线并觉醒；验证进入 Era 1 后 0 跨时代数值残留！
  eng.state.evo.ecoMomentum.global = 0.08;
  eng.state.evo.ecoMomentum.cap = 0.12;
  eng.state.evo.structs.ribosome = 5;
  eng.dispatch({ type: 'evo_gene', channelId: 'replication', delta: 3 });
  for (const nid of D.getEvolutionPathForSpecies('homo_sapiens')) {
    if (eng.state.evo.techs[nid]) continue;
    eng.state.evo.rna = 9000; eng.state.evo.dna = 9000; eng.state.evo.protein = 9000; eng.state.evo.atp = 9000; eng.state.evo.biomass = 9000;
    while (eng.state.evo.activeCrisis) {
      const c = SIM.formulas.getEvoCrisisDef(eng.state.evo.activeCrisis, eng.state.evo);
      if ((c.reqNodes || []).some(req => !eng.state.evo.techs[req])) break;
      assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, true);
    }
    assert.strictEqual(eng.dispatch({ type: 'evo_node', nodeId: nid }).ok, true, `Human node ${nid} failed`);
  }
  while (eng.state.evo.activeCrisis) {
    eng.state.evo.rna = 9000; eng.state.evo.dna = 9000; eng.state.evo.protein = 9000; eng.state.evo.atp = 9000; eng.state.evo.biomass = 9000;
    assert.strictEqual(eng.dispatch({ type: 'evo_resolve_crisis' }).ok, true);
  }
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken', habitat: 'valley' }).ok, true);

  const direct = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens', habitat: 'valley', planetSeed: 777 });
  assert.deepStrictEqual(eng.getProfile().mods, direct.getProfile().mods, 'Era 1-3 species mods must depend strictly on final species');
  assert.deepStrictEqual(eng.getProfile().activeEffectsList, direct.getProfile().activeEffectsList, 'Era 1-3 activeEffectsList must match final species only');
});

console.log(`\nResult: ${passed}/${passed + failed} passed.`);
process.exit(failed > 0 ? 1 : 0);
