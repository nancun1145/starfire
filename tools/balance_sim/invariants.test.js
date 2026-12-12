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

// 3. Era 0 零剧透渐进演化闭环 + 9 细胞科技 + 诱变脉冲守恒 + 4 层生命之树神经觉醒
test('3. Era 0 progressive discovery, 9 cellular techs, mutagenic pulse conservation, and 4-tier tree awakening', () => {
  const eng = SIM.createEngine({ planetSeed: 42 });
  assert.strictEqual(eng.state.era, 0);
  const ui0 = eng.getUISnapshot();
  assert.strictEqual(ui0.era, 0);
  assert.strictEqual(ui0.resources.length, 0);
  assert.strictEqual(ui0.buildings.length, 0);
  assert.strictEqual(ui0.techsAvailable.length, 0);
  assert.strictEqual(ui0.evolution.dnaUnlocked, false, 'DNA must stay hidden at t=0 until RNA >= 2');
  assert.strictEqual(ui0.evolution.structs.length, 0, 'Structures must stay hidden at t=0 (progressive discovery)');
  assert.strictEqual(ui0.evolution.treeUnlocked, false, 'Evolution tree must stay hidden before homeobox_reg');
  assert.strictEqual(eng.getVisualSnapshot().layer, 'L0');

  // DNA 点击在未解锁或无 RNA 时严禁白嫖
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'dna' }).ok, false);
  for (let i = 0; i < 4; i++) eng.dispatch({ type: 'evo_click', target: 'rna' });
  assert.strictEqual(eng.getUISnapshot().evolution.dnaUnlocked, true, 'RNA >= 2 unlocks DNA');
  const rnaBefore = eng.state.evo.rna;
  assert.strictEqual(eng.dispatch({ type: 'evo_click', target: 'dna' }).ok, true);
  assert.ok(Math.abs((rnaBefore - eng.state.evo.rna) - 2) < 1e-6, 'DNA must strictly consume 2 RNA');

  // 推进前 6 项全物种统一细胞科技（无任何早熟分叉）+ 测试诱变脉冲守恒
  eng.state.evo.structs.organelles = 2;
  eng.state.evo.structs.nucleus = 1;
  eng.state.evo.structs.eukaryote = 1;
  eng.state.evo.rna = 900;
  eng.state.evo.dna = 1600;
  eng.state.evo.peakRna = 900;
  eng.state.evo.peakDna = 1600;
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'ribozyme_catalysis' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'dna_proofreading' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'endosymbiosis' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'mitochondria' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'sexual_reproduction' }).ok, true);

  // 诱变脉冲必须严格消耗 RNA 且不得越过 DNA 上限
  eng.state.evo.dna = 10;
  eng.state.evo.rna = 60;
  const pRes = eng.dispatch({ type: 'evo_pulse' });
  assert.strictEqual(pRes.ok, true);
  assert.ok(pRes.rnaSpent > 0 && pRes.dnaGain > 0 && Math.abs(eng.state.evo.rna - (60 - pRes.rnaSpent)) < 1e-6);

  // 多细胞化降低细胞核蠕变
  eng.state.evo.rna = 2000;
  eng.state.evo.dna = 3000;
  assert.strictEqual(SIM.formulas.getEvoStructScale(eng.state, D.EVO_STRUCT_BY_ID.nucleus), 1.36);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'multicellularity' }).ok, true);
  assert.strictEqual(SIM.formulas.getEvoStructScale(eng.state, D.EVO_STRUCT_BY_ID.nucleus), 1.24, 'multicellularity must reduce nucleus creep');
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'homeobox_reg' }).ok, true);

  // 走完 4 层生命之树（水栖动物 -> 头足软体 -> 章鱼族）并神经觉醒进入 Era 1
  for (const brId of D.getEvolutionTreePathForSpecies('octigoran')) {
    assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: brId }).ok, true, `Branch ${brId} failed`);
  }
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken', speciesId: 'octigoran' }).ok, true);
  assert.strictEqual(eng.state.era, 1);
  assert.strictEqual(eng.state.origin.speciesId, 'octigoran');
  assert.ok(eng.state.origin.planetAffixId, 'Planet geological affix assigned');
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

// 16. Era 0 前 6 项细胞科技全物种完全统一（0 早熟分叉）、23 物种全覆盖 4 层生命之树、且文明特质 100% 仅取决于最终物种
test('16. Era 0 has ZERO forks before homeobox_reg, covers all 23 species in 4-tier tree, and grants ZERO Era 1-3 carryover', () => {
  const eng = SIM.createEngine({ planetSeed: 777 });
  eng.state.evo.structs.organelles = 2;
  eng.state.evo.structs.nucleus = 1;
  eng.state.evo.structs.eukaryote = 1;
  eng.state.evo.structs.mitochondria = 1;
  eng.state.evo.rna = 5000;
  eng.state.evo.dna = 5000;
  eng.state.evo.peakRna = 5000;
  eng.state.evo.peakDna = 5000;

  // 在研发前 6 项统一细胞科技之前，绝对不允许出现任何分叉！
  const preForkTechs = ['ribozyme_catalysis', 'dna_proofreading', 'endosymbiosis', 'sexual_reproduction', 'multicellularity'];
  for (const tid of preForkTechs) {
    assert.strictEqual(eng.getUISnapshot().evolution.treeUnlocked, false, `Tree must remain locked before ${tid}`);
    assert.strictEqual(eng.getUISnapshot().evolution.branches.length, 0, `No forks allowed before homeobox_reg`);
    assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: tid }).ok, true, `Failed early tech ${tid}`);
  }
  assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: 'kingdom_animal' }).ok, false, 'Cannot branch before homeobox_reg');

  // 研发「同源异形基因调控」后正式开启生命之树（Layer 0: 生物界 3 选 1）
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'homeobox_reg' }).ok, true);
  const uiTree = eng.getUISnapshot();
  assert.strictEqual(uiTree.evolution.treeUnlocked, true);
  assert.strictEqual(uiTree.evolution.branches.length, 3, 'Layer 0 of tree must offer 3 biological kingdoms');

  // 验证全部 23 物种均可通过 4 层生命之树精确抵达
  for (const sp of D.SPECIES_CATALOG) {
    const p = D.getEvolutionTreePathForSpecies(sp.id);
    assert.strictEqual(p.length, 4, `Species ${sp.id} must have a 4-tier evolution tree path`);
  }

  // 走完人类路线（含后 3 项并行细胞科技）并觉醒，其 Era 1 属性必须与直开人类 100% 完全一致
  const humanPath = D.getEvolutionTreePathForSpecies('homo_sapiens');
  assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: humanPath[0] }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'chemotaxis' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: humanPath[1] }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'homeostasis' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_buy', structId: 'neural_ganglion' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: humanPath[2] }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_research', techId: 'encephalization' }).ok, true);
  assert.strictEqual(eng.dispatch({ type: 'evo_choose_branch', branchId: humanPath[3] }).ok, true);
  assert.strictEqual(eng.getUISnapshot().evolution.techsDone.length, 9, 'All 9 universal cellular techs researched');
  assert.strictEqual(eng.dispatch({ type: 'evo_awaken', speciesId: 'homo_sapiens', habitat: 'valley' }).ok, true);

  const direct = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens', habitat: 'valley', planetSeed: 777 });
  assert.deepStrictEqual(eng.getProfile().mods, direct.getProfile().mods, 'Era 1-3 species mods must depend strictly on final species');
  assert.deepStrictEqual(eng.getProfile().activeEffectsList, direct.getProfile().activeEffectsList, 'Era 1-3 activeEffectsList must match final species only');
});

console.log(`\nResult: ${passed}/${passed + failed} passed.`);
process.exit(failed > 0 ? 1 : 0);
