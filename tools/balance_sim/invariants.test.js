#!/usr/bin/env node
'use strict';

// 星火 Sim Core V2 · 自动化不变量与回归测试套件
// 验证：0 经济守恒漏洞、0 剧透泄漏、0 水栖禁用词泄漏、视觉三阶段单调性、不计算离线收益、星火重置闭环、物种单一数据源。

const assert = require('assert');
const SIM = require('../../js/sim/index');
const DATA = SIM.data;
const F = SIM.formulas;

let passed = 0;
let failed = 0;

function test(name, fn) {
  try {
    fn();
    passed++;
    console.log(`  [PASS] ${name}`);
  } catch (err) {
    failed++;
    console.error(`  [FAIL] ${name}`);
    console.error(`         ${err.message}`);
  }
}

console.log('=== Starfire Sim Core V2 · Invariants & Regression Suite ===\n');

// -------------------------------------------------------------------------
// 1. 数据完整性与 DAG 校验
// -------------------------------------------------------------------------
test('Data DAG: all 89 techs have valid prereqs, extraReq buildings, and no cycles', () => {
  assert.strictEqual(DATA.TECHS.length, 89, `Expected 89 techs, got ${DATA.TECHS.length}`);
  const visited = new Set();
  const stack = new Set();
  function dfs(id) {
    if (stack.has(id)) throw new Error(`Cycle detected at tech: ${id}`);
    if (visited.has(id)) return;
    stack.add(id);
    const t = DATA.TECH_BY_ID[id];
    assert.ok(t, `Missing tech ${id}`);
    for (const pid of (t.prereqs || [])) {
      assert.ok(DATA.TECH_BY_ID[pid], `Tech ${id} has unknown prereq ${pid}`);
      assert.ok(DATA.TECH_BY_ID[pid].era <= t.era, `Tech ${id} (Era ${t.era}) depends on future era tech ${pid}`);
      dfs(pid);
    }
    if (t.extraReq && t.extraReq.buildings) {
      for (const bid of Object.keys(t.extraReq.buildings)) {
        assert.ok(DATA.BUILDING_BY_ID[bid], `Tech ${id} extraReq references unknown building ${bid}`);
      }
    }
    stack.delete(id);
    visited.add(id);
  }
  for (const t of DATA.TECHS) dfs(t.id);
});

test('Data Cliff Fixes: imperial_academy knowledge <= 3600 & Era 3 tech steel <= 8500', () => {
  const aca = DATA.TECH_BY_ID.imperial_academy;
  assert.ok(aca.cost.knowledge <= 3600, `imperial_academy knowledge too high: ${aca.cost.knowledge}`);
  const techSteel = DATA.TECHS.reduce((s, t) => s + (t.cost.steel || 0), 0);
  const wonderSteel = DATA.WONDERS.iron.stages.reduce((s, st) => s + (st.cost.steel || 0), 0);
  assert.ok(techSteel <= 8500, `Era 3 tech steel cliff not fixed: ${techSteel}`);
  assert.ok(wonderSteel <= 5500, `Iron wonder steel cliff not fixed: ${wonderSteel}`);
});

test('Species Single Source of Truth: all 23 species compute clean auto-generated descriptions', () => {
  assert.strictEqual(DATA.SPECIES_CATALOG.length, 23);
  for (const sp of DATA.SPECIES_CATALOG) {
    const prof = DATA.computeTraitProfile({ speciesId: sp.id });
    assert.ok(prof.activeEffectsList.length >= 5, `${sp.id} missing auto effects`);
    for (const fx of prof.activeEffectsList) {
      assert.ok(fx.desc && fx.desc.length > 2, `${sp.id} empty auto description for ${fx.name}`);
    }
  }
});

// -------------------------------------------------------------------------
// 2. 水栖 5 族 100% 零干陆/明火禁用词核验
// -------------------------------------------------------------------------
test('Aquatic 0-Leak Lexicon: all 5 aquatic species have zero banned dry-land/open-fire words across all UI texts', () => {
  const BANNED = ['明火', '篝火', '木炭', '干砖', '马车', '农夫', '伐木', '煤炭', '晒太阳', '沙漠', '陆地', '草原', '砍树', '种地', '小麦', '旱灾'];
  const aquaticIds = ['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian'];

  for (const spId of aquaticIds) {
    const eng = SIM.createEngine({ origin: { speciesId: spId } });
    // 解锁全部科技以便扫描全部可能呈现给玩家的文本
    for (const t of DATA.TECHS) eng.state.techs[t.id] = true;
    eng.state.era = 3;
    for (const b of DATA.BUILDINGS) eng.state.buildings[b.id] = 2;
    eng.tick(0.5);
    const ui = eng.getUISnapshot();
    const strings = [];
    const walk = (obj, path) => {
      if (typeof obj === 'string') strings.push({ path, text: obj });
      else if (Array.isArray(obj)) obj.forEach((v, i) => walk(v, `${path}[${i}]`));
      else if (obj && typeof obj === 'object') {
        for (const [k, v] of Object.entries(obj)) walk(v, `${path}.${k}`);
      }
    };
    walk(ui, spId);
    for (const ev of DATA.DILEMMA_EVENTS) {
      strings.push({ path: `${spId}.ev.${ev.id}.title`, text: ev.oceanTitle });
      strings.push({ path: `${spId}.ev.${ev.id}.desc`, text: ev.oceanDesc });
      for (const ch of ev.choices) strings.push({ path: `${spId}.ev.${ev.id}.${ch.id}`, text: ch.oceanLabel });
    }

    for (const item of strings) {
      for (const word of BANNED) {
        assert.ok(!item.text.includes(word), `Aquatic leak (${spId}): found "${word}" at ${item.path} -> "${item.text}"`);
      }
    }
  }
});

// -------------------------------------------------------------------------
// 3. 四大 P0 经济守恒铁律 + 备冬/堆肥守恒核验
// -------------------------------------------------------------------------
test('P0-1a Conservation: Trade route import with 0 gold delivers 0 free goods', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.techs.coinage = true;
  eng.state.techs.agora_market = true;
  eng.state.techs.river_wharf = true;
  eng.state.techs.prospecting = true;
  eng.state.techs.tin_prospecting = true;
  eng.state.buildings.harbor_wharf = 2;
  eng.state.taxRate = 0; // 0 税收
  eng.state.jobs.banker = 0;
  eng.state.res.gold = 0;
  eng.state.res.tin = 0;
  eng.state.jobs.miner = 0;
  eng.state.buildings.metal_mine = 0;

  const r = eng.dispatch({ type: 'SET_TRADE_ROUTE', payload: { resId: 'tin', value: 3 } });
  assert.strictEqual(r.ok, true);
  eng.tick(10);
  assert.strictEqual(eng.state.res.tin, 0, `Imported free tin with 0 gold: ${eng.state.res.tin}`);
  assert.strictEqual(eng.getRates().importThrottle, 0);
});

test('P0-1b Conservation: Trade route export with 0 stock & 0 production mints 0 free gold', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.techs.coinage = true;
  eng.state.techs.agora_market = true;
  eng.state.techs.river_wharf = true;
  eng.state.techs.bone_tools = true;
  eng.state.buildings.harbor_wharf = 2;
  eng.state.taxRate = 0;
  eng.state.jobs.farmer = 1;
  eng.state.jobs.quarry = 0;
  eng.state.techs.quarrying = true; // 禁用 farmer 兼采石
  eng.state.res.stone = 0;
  eng.state.res.gold = 0;

  const r = eng.dispatch({ type: 'SET_TRADE_ROUTE', payload: { resId: 'stone', value: -3 } });
  assert.strictEqual(r.ok, true);
  eng.tick(10);
  assert.strictEqual(eng.state.res.gold, 0, `Minted free gold from 0 stone: ${eng.state.res.gold}`);
});

test('P0-1c Anti-Arbitrage: sellPrice <= buyPrice * 0.85 across max discount/bonus stacks', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'pterosaur' } });
  for (const t of DATA.TECHS) eng.state.techs[t.id] = true;
  eng.state.gov = 'guild_commonwealth';
  eng.state.doctrines.bronze_expansion = 'maritime_commerce';
  eng.state.buildings.market = 10;
  for (const r of DATA.BASE_RESOURCES) {
    if (!r.tradeable) continue;
    const buy = F.getMarketUnitPrice(eng.state, eng.profile, r.id, 'buy');
    const sell = F.getMarketUnitPrice(eng.state, eng.profile, r.id, 'sell');
    assert.ok(sell <= buy * 0.85 + 1e-6, `Arbitrage possible on ${r.id}: sell=${sell}, buy=${buy}`);
  }
});

test('P0-2 Conservation: 1 coal mine CANNOT power 20 steam boilers for free', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.era = 3;
  eng.state.techs.coal_prospecting = true;
  eng.state.techs.mechanical_power = true;
  eng.state.techs.experimental_steam = true;
  eng.state.buildings.coal_mine = 1; // ~0.9 coal/s
  eng.state.buildings.steam_boiler = 20;
  eng.state.power.boilersEnabled = 20;
  eng.state.res.coal = 0;
  eng.state.jobs.coal_miner = 0;

  eng.tick(5);
  const pwr = eng.getRates().power;
  assert.ok(pwr.activeBoilers <= 2, `1 coal mine powered ${pwr.activeBoilers} boilers!`);
  assert.ok(pwr.boilerMW <= 12, `Free boiler MW leak: ${pwr.boilerMW}`);
  assert.ok(pwr.boilerCoalUse <= (eng.state.res.coal + 2.0), 'Boiler coal consumption unbacked');
});

test('P0-3 Conservation: Blast furnace with 0 wood & 0 coal gives 0% iron boost & 0 steel', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.era = 3;
  eng.state.techs.bloomery_iron = true;
  eng.state.techs.coal_prospecting = true;
  eng.state.techs.blast_furnace_tech = true;
  eng.state.techs.steel_carburizing = true;
  eng.state.techs.stone_axe = true;
  eng.state.buildings.smelter = 6;
  eng.state.buildings.metal_mine = 2;
  eng.state.buildings.coal_mine = 0;
  eng.state.jobs.lumberjack = 0;
  eng.state.jobs.coal_miner = 0;
  eng.state.jobs.miner = 1;
  eng.state.res.lumber = 0;
  eng.state.res.coal = 0;
  eng.state.res.iron_ore = 100;
  eng.state.furnace = { woodFuel: 3, coalFuel: 3, ironBoost: 3, steelMode: 3 };

  eng.tick(2);
  const f = eng.getRates().furnace;
  assert.strictEqual(f.ironBoostPct, 0, `Free iron boost with 0 fuel: +${f.ironBoostPct}%`);
  assert.strictEqual(f.steelProd, 0, `Free steel with 0 fuel: ${f.steelProd}`);
});

test('P0-4 Conservation & Fairness: Manual steel reasonable ratio & Proportional crafter never starves glass/masonry', () => {
  const steelRecipe = DATA.CRAFT_RES_BY_ID.steel.recipe;
  assert.ok(steelRecipe.iron_ore <= 6 && !steelRecipe.iron, `Manual steel still inflated: ${JSON.stringify(steelRecipe)}`);

  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.era = 3;
  for (const tid of ['stone_axe', 'quarrying', 'cordage', 'workshop_tech', 'pottery', 'coal_prospecting', 'glass_blowing', 'shelter']) {
    eng.state.techs[tid] = true;
  }
  eng.state.buildings.housing = 6;
  eng.state.buildings.workshop = 3;
  eng.state.buildings.glass_foundry = 2;
  eng.state.pop = 12;
  eng.state.jobs = { farmer: 3, lumberjack: 2, quarry: 1, miner: 0, coal_miner: 2, smelter: 0, artisan: 4, banker: 0, scholar: 0, soldier: 0 };
  eng.state.res.food = 100;
  eng.state.res.lumber = 100;
  eng.state.res.furs = 100;
  eng.state.res.coal = 100;
  eng.state.res.stone = 20; // 低库存紧缺石料（低于 25% 软保底）！
  eng.tick(1);
  const rates = eng.getRates();
  assert.ok(rates.crafts.tools > 0, 'tools should run');
  assert.ok(rates.crafts.masonry > 0, 'masonry starved by tools!');
  assert.ok(rates.crafts.glass > 0, 'glass starved by tools!');
});

test('Era 1 Toy 1A Conservation: Preservation requires surplus food + fuel; 0 wood => 0 rations', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.techs.fire = true;
  eng.state.techs.storage = true;
  eng.state.techs.drying_smoke = true;
  eng.state.techs.stone_axe = true;
  eng.state.buildings.granary = 1;
  eng.state.buildings.housing = 2;
  eng.state.pop = 4;
  eng.state.jobs.farmer = 4;
  eng.state.jobs.lumberjack = 0;
  eng.state.res.food = 120;
  eng.state.res.lumber = 0;
  eng.state.res.rations = 0;
  eng.dispatch({ type: 'SET_PRESERVE_RATIO', payload: { ratio: 0.5 } });
  eng.tick(5);
  assert.strictEqual(eng.state.res.rations, 0, 'Created rations with 0 lumber fuel!');

  // 给予木材后严格按 80% 质量守恒转化且消耗木材
  eng.state.res.lumber = 80;
  const beforeLumber = eng.state.res.lumber;
  eng.tick(5);
  assert.ok(eng.state.res.rations > 0, 'Should produce rations when lumber + food surplus present');
  assert.ok(eng.state.res.lumber < beforeLumber, 'Preservation must consume lumber fuel');
});

test('4A Clade Divergence: Fungi compost produces rations from wood without farmers; Carnivore gets 92% drying', () => {
  const fungi = SIM.createEngine({ origin: { speciesId: 'mycelial' }, disableRandomEvents: true, disableRaids: true });
  fungi.state.techs.stone_axe = true;
  fungi.state.techs.drying_smoke = true;
  fungi.state.buildings.housing = 2;
  fungi.state.buildings.granary = 1;
  fungi.state.pop = 4;
  fungi.state.jobs.farmer = 0;
  fungi.state.jobs.lumberjack = 4;
  fungi.dispatch({ type: 'SET_PRESERVE_RATIO', payload: { ratio: 0.4 } });
  fungi.tick(5);
  assert.ok(fungi.getRates().preserve.mode === 'compost', 'Fungi must use compost mode');
  assert.ok(fungi.state.res.rations > 0, 'Fungi compost must produce rations from lumber');

  const wolf = SIM.createEngine({ origin: { speciesId: 'lupine' } });
  assert.strictEqual(wolf.profile.mods.preserveEfficiency, 0.92, 'Carnivore must get 92% drying efficiency');
});

// -------------------------------------------------------------------------
// 4. 2A 严格零剧透 + 视觉三阶段生长（0/1/2）不变量
// -------------------------------------------------------------------------
test('2A Zero-Spoiler Day 1: no future techs, no future resources, no doctrines, no wonders, no prestige', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' } });
  const ui = eng.getUISnapshot();
  const vis = eng.getVisualSnapshot();

  assert.strictEqual(ui.header.era, 1);
  assert.deepStrictEqual(ui.techs.available.map(t => t.id), ['club']);
  assert.strictEqual(ui.techs.done.length, 0);
  assert.strictEqual(ui.doctrines.length, 0);
  assert.strictEqual(ui.wonders.length, 0);
  assert.strictEqual(ui.prestige, null);
  assert.deepStrictEqual(ui.resources.map(r => r.id), ['food', 'lumber']);
  assert.strictEqual(ui.buildings.length, 0);
  assert.strictEqual(vis.unlockedZones.includes('farm'), false);
  assert.strictEqual(vis.unlockedZones.includes('academy'), false);
  assert.strictEqual(vis.unlockedLayers.includes('planet'), false);
  assert.strictEqual(vis.unlockedLayers.includes('continent'), false);
});

test('Visual Snapshot zoneStages (0/1/2) & upgradeTech strictness: no instant jump on 1 hut or era promotion', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' } });
  let vis = eng.getVisualSnapshot();
  assert.strictEqual(vis.zoneStages.center, 0);
  assert.strictEqual(vis.zoneStages.farm, 0);
  assert.strictEqual(vis.buildingTiers.housing, 0);

  // 建 1 座窝棚 -> Stage 1（绝不跳 Stage 2！）
  eng.state.techs.shelter = true;
  eng.state.res.lumber = 500;
  eng.state.res.stone = 500;
  eng.dispatch({ type: 'BUILD', payload: { id: 'housing' } });
  vis = eng.getVisualSnapshot();
  assert.strictEqual(vis.zoneStages.center, 1, '1 hut must be Stage 1, not Stage 2');
  assert.strictEqual(vis.buildingTiers.housing, 1);

  // 原地升 Era 2 但尚未研究 brick_housing -> 外观阶位保持 T1，绝不白嫖换皮！
  eng.state.era = 2;
  vis = eng.getVisualSnapshot();
  assert.strictEqual(vis.buildingTiers.housing, 1, 'Era promotion without upgradeTech must not upgrade building tier');
  assert.strictEqual(vis.zoneEraStyle.center, 1, 'Era promotion without upgradeTech must not jump zoneEraStyle');

  // 原地升 Era 3 但尚未研究 imperial_academy -> academy 依然严格隐藏！
  eng.state.era = 3;
  vis = eng.getVisualSnapshot();
  assert.strictEqual(vis.unlockedZones.includes('academy'), false, 'academy leaked by era===3 without imperial_academy!');
  assert.strictEqual(vis.zoneStages.academy, 0);
});

// -------------------------------------------------------------------------
// 5. 决策 5：严格不计算离线收益
// -------------------------------------------------------------------------
test('5-NoOffline: hydrate after 10 hours elapsed wall-clock changes ZERO resources or playSec', () => {
  const eng1 = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' } });
  eng1.tick(30);
  const t0 = 1700000000000;
  const saved = eng1.serialize(t0);

  // 模拟 10 小时后读档
  const eng2 = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' } });
  const ok = eng2.hydrate(saved);
  assert.strictEqual(ok, true);
  assert.strictEqual(eng2.state.totalPlaySec, saved.totalPlaySec);
  assert.strictEqual(eng2.state.res.food, saved.res.food);
  assert.strictEqual(eng2.state.res.lumber, saved.res.lumber);
  assert.strictEqual(eng2.state.pop, saved.pop);
});

// -------------------------------------------------------------------------
// 6. 星火重置闭环（T1 临界协议）与 CRISPR 基因改造验证
// -------------------------------------------------------------------------
test('Prestige Reset & CRISPR Loop: dawn_of_steam unlocks T1 reset, grants Embers/Mastery, and upgrades Run 2', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  for (const t of DATA.TECHS) eng.state.techs[t.id] = true;
  eng.state.era = 3;
  eng.state.pop = 60;
  eng.state.stats.knowledgeSpent = 180000;
  eng.state.wonders = { stone: 4, bronze: 4, iron: 4 };
  eng.state.unified = true;
  eng.tick(1);

  const uiPre = eng.getUISnapshot();
  assert.ok(uiPre.prestige && uiPre.prestige.t1Preview.eligible, 'T1 prestige should be eligible after dawn_of_steam');
  assert.ok(uiPre.prestige.t1Preview.embers >= 60, `Expected substantial embers, got ${uiPre.prestige.t1Preview.embers}`);

  const resetRes = eng.dispatch({ type: 'PRESTIGE_RESET', payload: { tierId: 'T1_CRITICAL', nextOrigin: { speciesId: 'octigoran' } } });
  assert.strictEqual(resetRes.ok, true);
  assert.strictEqual(eng.state.era, 1);
  assert.strictEqual(eng.state.pop, 1);
  assert.strictEqual(eng.state.origin.speciesId, 'octigoran');
  assert.strictEqual(eng.state.prestige.resets, 1);
  assert.ok(eng.state.prestige.embers >= 60);
  assert.ok(eng.state.prestige.masteryPct >= 1.5);

  const creepRes = eng.dispatch({ type: 'BUY_CRISPR', payload: { id: 'creep' } });
  assert.strictEqual(creepRes.ok, true);
  assert.strictEqual(eng.state.prestige.crispr.creep, 1);

  // 验证 Run 2 全局产出倍率严格 > 1.0 且建筑涨价指数确实降低
  const run2Mult = SIM.prestige.getGlobalMult(eng.state.prestige);
  assert.ok(run2Mult > 1.15, `Run 2 globalMult should grow meaningfully, got ${run2Mult}`);
  assert.strictEqual(SIM.prestige.getCreepDelta(eng.state.prestige), -0.01);
});

// -------------------------------------------------------------------------
// 7. 电网自定义优先级排序验证
// -------------------------------------------------------------------------
test('Priority Power Grid: reordering priorityOrder shifts brownout cleanly to lowest-priority module', () => {
  const eng = SIM.createEngine({ origin: { speciesId: 'homo_sapiens' }, disableRandomEvents: true, disableRaids: true });
  eng.state.era = 3;
  eng.state.techs.mechanical_power = true;
  eng.state.buildings.watermill = 2; // 春季约 6 MW
  eng.state.seasonProgress = 0.2; // 春季 hydro=1.05 -> 6.3 MW
  eng.dispatch({ type: 'SET_POWER_MILL_SLOTS', payload: { value: 2 } });

  // 优先级 academy (3MW) + craft (2MW) 先供 -> mines/cement 断电
  const r = eng.dispatch({ type: 'REORDER_POWER_PRIORITY', payload: { order: ['academy', 'craft', 'mines', 'cement'] } });
  assert.strictEqual(r.ok, true);
  const pwr = eng.getRates().power;
  assert.strictEqual(pwr.active.academy, true);
  assert.strictEqual(pwr.active.craft, true);
  assert.strictEqual(pwr.brownout.mines, true);
  assert.strictEqual(pwr.brownout.cement, true);
});

console.log(`\nSummary: ${passed} passed, ${failed} failed.`);
if (failed > 0) process.exit(1);
