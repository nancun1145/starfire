#!/usr/bin/env node
'use strict';

// 星火 Sim Core V2 · 多物种 × 陆/海全通自动化平衡压测脚本
// 支持 --all 跑满全部 23 物种，默认跑 8 个覆盖全部 5 类群 + 陆海栖息地的代表物种 + Run 2 声望提速验证。

const SIM = require('../../js/sim/index');
const { runBotPlaythrough } = require('./bot_player');

const DATA = SIM.data;
const runAll = process.argv.includes('--all');

const REPRESENTATIVE = [
  { speciesId: 'homo_sapiens', habitat: 'valley',   label: '人类·河谷(标准基准)' },
  { speciesId: 'octigoran',    habitat: 'coastal',  label: '章鱼·深海(水栖标准)' },
  { speciesId: 'mycelial',     habitat: 'taiga',    label: '菌网·寒林(真菌堆肥)' },
  { speciesId: 'lupine',       habitat: 'savanna',  label: '狼族·草原(肉食狩猎)' },
  { speciesId: 'arborean',     habitat: 'valley',   label: '巨木·河谷(植物光合)' },
  { speciesId: 'laminarian',   habitat: 'coastal',  label: '巨藻·深海(水栖植物)' },
  { speciesId: 'pterosaur',    habitat: 'coastal',  label: '翼龙·海湾(飞行商贸)' },
  { speciesId: 'antid',        habitat: 'highland', label: '蚁族·矿区(节肢低爬)' }
];

const targets = runAll
  ? DATA.SPECIES_CATALOG.map(sp => ({
      speciesId: sp.id,
      habitat: DATA.getRecommendedHabitat(sp),
      label: `${sp.name}(${DATA.isAquaticSpecies(sp.id) ? '海' : '陆'}/${DATA.getCladeRuleId(sp.id)})`
    }))
  : REPRESENTATIVE;

function fmtMin(sec) {
  if (sec === null || sec === undefined) return 'DNF';
  return (sec / 60).toFixed(1) + 'm';
}

console.log(`=== Starfire Sim Core V2 · Multi-Species Run-1 (0 Prestige, 1x) Balance Report (${targets.length} species) ===\n`);
console.log(
  'Species'.padEnd(28) +
  'Era1'.padStart(8) +
  'Era2'.padStart(8) +
  'Era3'.padStart(8) +
  'Total'.padStart(9) +
  'PeakG'.padStart(7) +
  'Pop'.padStart(5) +
  'Lib<Ac'.padStart(7) +
  'Starv'.padStart(7) +
  'Embr'.padStart(6) +
  'Status'.padStart(8)
);
console.log('-'.repeat(100));

const results = [];
for (const t of targets) {
  const r = runBotPlaythrough({
    origin: { speciesId: t.speciesId, habitat: t.habitat },
    maxSimSec: 12 * 3600,
    seed: 20261211
  });
  results.push({ target: t, r });
  const e1 = r.era2Sec;
  const e2 = (r.era3Sec && r.era2Sec) ? (r.era3Sec - r.era2Sec) : null;
  const e3 = (r.steamDawnSec && r.era3Sec) ? (r.steamDawnSec - r.era3Sec) : null;
  console.log(
    t.label.padEnd(24) +
    fmtMin(e1).padStart(8) +
    fmtMin(e2).padStart(8) +
    fmtMin(e3).padStart(8) +
    fmtMin(r.steamDawnSec).padStart(9) +
    (r.peakGlobalBase.toFixed(2) + 'x').padStart(7) +
    String(r.peakPop).padStart(5) +
    String(r.maxLibrariesBeforeAcademy).padStart(7) +
    (r.starvingSec + 's').padStart(7) +
    String(r.t1Reward ? r.t1Reward.embers : 0).padStart(6) +
    (r.completed ? 'PASS' : `E${r.finalEra}/${r.techsDone}`).padStart(8)
  );
}

// 统计方差与验收红线
const completed = results.filter(x => x.r.completed);
if (completed.length > 0) {
  const totals = completed.map(x => x.r.steamDawnSec / 60);
  const e1s = completed.map(x => x.r.era2Sec / 60);
  const e2s = completed.map(x => (x.r.era3Sec - x.r.era2Sec) / 60);
  const e3s = completed.map(x => (x.r.steamDawnSec - x.r.era3Sec) / 60);
  const avg = arr => arr.reduce((a, b) => a + b, 0) / arr.length;
  const meanTot = avg(totals);
  const minTot = Math.min(...totals);
  const maxTot = Math.max(...totals);
  const spreadPct = ((maxTot - minTot) / (2 * meanTot) * 100).toFixed(1);
  console.log('\n--- Run-1 Aggregate Statistics ---');
  console.log(`Completed: ${completed.length}/${results.length}`);
  console.log(`Mean Era 1: ${avg(e1s).toFixed(1)}m | Mean Era 2: ${avg(e2s).toFixed(1)}m | Mean Era 3: ${avg(e3s).toFixed(1)}m | Mean Total: ${meanTot.toFixed(1)}m (${(meanTot / 60).toFixed(2)}h)`);
  console.log(`Species Total Range: ${minTot.toFixed(1)}m .. ${maxTot.toFixed(1)}m (half-spread ±${spreadPct}%)`);
  console.log(`Max Libraries before imperial_academy: ${Math.max(...completed.map(x => x.r.maxLibrariesBeforeAcademy))}`);
}

// 额外跑 1 组 Run-2 声望重置闭环压测（验证重置→买 CRISPR→二周目真实提速）
if (completed.length > 0) {
  const run1 = completed[0].r;
  const eng = run1.engine;
  const resetRes = eng.dispatch({
    type: 'PRESTIGE_RESET',
    payload: { tierId: 'T1_CRITICAL', nextOrigin: { speciesId: 'octigoran', habitat: 'coastal' } }
  });
  if (resetRes.ok) {
    // 典型 Evolve 二周目策略：先买 1 级 Creep (-0.01 建筑爬坡)，保留剩余余烬吃对数全局产出红利！
    eng.dispatch({ type: 'BUY_CRISPR', payload: { id: 'creep' } });
    const run2 = runBotPlaythrough({
      origin: { speciesId: 'octigoran', habitat: 'coastal' },
      prestige: eng.state.prestige,
      maxSimSec: 12 * 3600,
      seed: 20261212
    });
    const run1Oct = results.find(x => x.target.speciesId === 'octigoran');
    const refSec = run1Oct ? run1Oct.r.steamDawnSec : (completed.reduce((s, x) => s + x.r.steamDawnSec, 0) / completed.length);
    const speedupPct = ((1 - run2.steamDawnSec / refSec) * 100).toFixed(1);
    console.log('\n--- Run-2 Prestige Verification (Post T1 Reset + CRISPR Creep1, keeping remaining Embers) ---');
    console.log(`T1 Embers Earned: +${resetRes.reward.embers} | Spent: 40 (Creep 1) | Kept: ${eng.state.prestige.embers} | Mastery: ${eng.state.prestige.masteryPct}% | GlobalMult: ${SIM.prestige.getGlobalMult(eng.state.prestige).toFixed(2)}x`);
    console.log(`Run-2 (Octigoran) Total: ${fmtMin(run2.steamDawnSec)} vs Run-1 Octigoran (${fmtMin(refSec)}) -> ${speedupPct}% faster!`);
  }
}

if (completed.length < results.length) {
  console.error('\nERROR: Not all species completed Era 1-3 within 12h!');
  process.exit(1);
}
