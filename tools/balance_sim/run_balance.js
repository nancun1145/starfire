#!/usr/bin/env node
'use strict';

// 星火 Sim Core V3 · 23 物种全通平衡压测与二周目提速验证脚本
const SIM = require('../../js/sim/index');
const { runSpeciesSimulation } = require('./bot_player');

const args = process.argv.slice(2);
const runAll = args.includes('--all');
const targets = runAll
  ? SIM.data.SPECIES_CATALOG.map(s => s.id)
  : ['homo_sapiens', 'lupine', 'antid', 'octigoran', 'arborean', 'mycelial', 'corvid'];

console.log(`=== Starfire Sim Core V3 · Balance Simulation (${targets.length} species, Era 0 -> Era 3 T1) ===\n`);
const fmtMin = (s) => s === null || s === undefined ? 'N/A' : (s / 60).toFixed(1) + 'm';

const results = [];
for (const spId of targets) {
  const r = runSpeciesSimulation(spId, { includeEra0: true, maxSimSec: 36000 });
  results.push(r);
  console.log(
    `${r.speciesId.padEnd(17)} | ${r.finished ? 'PASS' : 'FAIL(E' + r.eraReached + ')'}` +
    ` | E0:${fmtMin(r.milestones.era0Sec).padStart(5)}` +
    ` E1:${fmtMin(r.milestones.era1Sec).padStart(6)}` +
    ` E2:${fmtMin(r.milestones.era2Sec).padStart(6)}` +
    ` E3:${fmtMin(r.milestones.era3Sec).padStart(6)}` +
    ` Tot:${fmtMin(r.milestones.totalSec).padStart(6)}` +
    ` | Starv:${String(r.starvationSec).padStart(2)}s` +
    ` | Web:${String(r.webIntegrity).padStart(3)}%` +
    ` | Sci(A/C/O/P):${r.archives}/${r.academies}/${r.observatories}/${r.printHalls}` +
    ` | Stm:${r.steamEngines}` +
    ` | Ord:${String(r.contractsDone).padStart(2)}` +
    ` | Emb:${r.resetEmbers}`
  );
}

const passed = results.filter(r => r.finished);
if (passed.length > 0) {
  const avg = (fn) => passed.reduce((a, r) => a + fn(r), 0) / passed.length;
  const totals = passed.map(r => r.milestones.totalSec);
  const minT = Math.min(...totals);
  const maxT = Math.max(...totals);
  const meanT = avg(r => r.milestones.totalSec);
  const halfSpread = ((maxT - minT) / 2 / meanT) * 100;

  console.log('\n--- Summary ---');
  console.log(`Passed: ${passed.length}/${results.length}`);
  console.log(`Mean Era0: ${fmtMin(avg(r => r.milestones.era0Sec))} | Era1: ${fmtMin(avg(r => r.milestones.era1Sec))} | Era2: ${fmtMin(avg(r => r.milestones.era2Sec))} | Era3: ${fmtMin(avg(r => r.milestones.era3Sec))} | Total: ${fmtMin(meanT)} (${(meanT / 3600).toFixed(2)}h optimal bot)`);
  console.log(`Spread: min=${fmtMin(minT)} max=${fmtMin(maxT)} half-spread=±${halfSpread.toFixed(1)}%`);
  console.log(`Max Starvation: ${Math.max(...results.map(r => r.starvationSec))}s | Avg Web Integrity: ${avg(r => r.webIntegrity).toFixed(1)}% | Avg Steam Engines: ${avg(r => r.steamEngines).toFixed(2)}`);

  // 二周目提速验证（T1 重置后买 creep 1 + evolve 1 再跑一次 octigoran）
  const r1 = passed.find(r => r.speciesId === 'octigoran') || passed[0];
  const p2 = SIM.prestige.applyPrestigeReset(SIM.prestige.createDefaultPrestige(), r1.state, 'T1_CRITICAL').prestige;
  const b1 = SIM.prestige.buyCrisprUpgrade(p2, 'creep').prestige;
  const b2 = SIM.prestige.buyCrisprUpgrade(b1, 'evolve').prestige;
  const r2 = runSpeciesSimulation(r1.speciesId, { includeEra0: true, prestige: b2, maxSimSec: 36000 });
  if (r2.finished) {
    const speedup = ((r1.milestones.totalSec - r2.milestones.totalSec) / r1.milestones.totalSec) * 100;
    console.log(`Run-2 (${r1.speciesId} with ${b2.embers} embers + creep1 + evolve1): ${fmtMin(r2.milestones.totalSec)} (${speedup.toFixed(1)}% faster than Run-1!)`);
  }
}

process.exit(passed.length === results.length ? 0 : 1);
