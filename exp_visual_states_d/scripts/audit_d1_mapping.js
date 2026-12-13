#!/usr/bin/env node
/**
 * Experiment D1 · Automated Visual-State Mapping Audit
 * Validates every single required counterexample, guard, read-only property, and legacy diff.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const crypto = require('crypto');

const OUT_DIR = '/home/antigravity/nancun1145/starfire/exp_visual_states_d';
const RESOLVER = require(path.join(OUT_DIR, 'resolver'));

function sha256Str(s) {
  return crypto.createHash('sha256').update(s).digest('hex');
}

function main() {
  const data = JSON.parse(fs.readFileSync(path.join(OUT_DIR, 'data/d1_samples.json'), 'utf8'));
  const byId = Object.fromEntries(data.samples.map(s => [s.id, s]));

  const audited = [];
  const assertions = [];
  const check = (name, fn) => {
    try {
      fn();
      assertions.push({ name, pass: true });
      console.log(`  [PASS] ${name}`);
    } catch (e) {
      assertions.push({ name, pass: false, error: e.message });
      console.error(`  [FAIL] ${name}: ${e.message}`);
      throw e;
    }
  };

  // Run resolver + legacy comparator on every sample with determinism & non-mutation proofs
  const planById = {};
  const legacyById = {};
  for (const s of data.samples) {
    const snapJsonBefore = JSON.stringify(s.snapshot);
    const plan1 = RESOLVER.resolveVisualPlan(s.snapshot);
    const plan2 = RESOLVER.resolveVisualPlan(s.snapshot);
    const snapJsonAfter = JSON.stringify(s.snapshot);

    assert.strictEqual(snapJsonBefore, snapJsonAfter, `Resolver mutated snapshot for ${s.id}`);
    assert.strictEqual(JSON.stringify(plan1), JSON.stringify(plan2), `Resolver non-deterministic for ${s.id}`);

    const legacy = RESOLVER.computeLegacyBehavior(s.stateSummary, s.snapshot, 'dblclick_river');
    planById[s.id] = plan1;
    legacyById[s.id] = legacy;

    audited.push({
      id: s.id,
      title: s.title,
      category: s.category,
      group: s.group,
      reachabilityVerdict: s.reachabilityVerdict,
      guardStatus: plan1.sceneGuard.status,
      simStages: s.snapshot && s.snapshot.zoneStages ? s.snapshot.zoneStages : null,
      renderedStages: Object.fromEntries(RESOLVER.ART_ZONE_IDS.map(z => [z, plan1.zones[z].renderedStage])),
      l3Allowed: plan1.l3Harbor.allowed,
      l3Mode: plan1.l3Harbor.mode,
      dockCargoTaskStatus: plan1.l3Harbor.dockCargoTaskStatus,
      conflictsCount: plan1.conflicts.length,
      warningsCount: plan1.warnings.length,
      legacyWorldManagerErrors: legacy.legacyWorldManagerErrors,
      legacyProxyMutations: legacy.legacyProxyMutations,
      planSha256: sha256Str(JSON.stringify(plan1))
    });
  }

  console.log('\n=== D1 Counterexample & Guard Assertions ===');

  check('1. River locked (C01) vs barter_law-only (C02): both S0, interaction eligibility distinct, zero-spoiler label', () => {
    const p1 = planById['C01_river_locked_s0'];
    const p2 = planById['C02_barter_law_no_facility_s0'];
    assert.strictEqual(p1.zones.river.renderedStage, 0);
    assert.strictEqual(p2.zones.river.renderedStage, 0);
    assert.strictEqual(p1.zones.river.interactionEligible, false);
    assert.strictEqual(p2.zones.river.interactionEligible, true);
    assert.strictEqual(p1.zones.river.playerLabel, null);
    assert.ok(p2.zones.river.playerLabel && !p2.zones.river.playerLabel.includes('货港'));
    assert.strictEqual(p1.l3Harbor.allowed, false);
    assert.strictEqual(p2.l3Harbor.allowed, false);
  });

  check('2. First barter_post (C03): river S1 renders thatched pier & raft, blocks full S2 L3', () => {
    const p = planById['C03_first_barter_post_s1'];
    assert.strictEqual(p.zones.river.simStage, 1);
    assert.strictEqual(p.zones.river.renderedStage, 1);
    assert.strictEqual(p.l3Harbor.allowed, false);
  });

  check('3. Era jump only with 0 buildings (C04): zero zones rendered above S0', () => {
    const p = planById['C04_era_jump_only_zero_buildings'];
    for (const z of RESOLVER.ART_ZONE_IDS) {
      assert.strictEqual(p.zones[z].renderedStage, 0, `${z} must stay S0`);
    }
  });

  check('4. Case A (watermill S2, no wharf) vs Case B (wharf S2, no watermill): strict wharf distinction', () => {
    const sA = byId['C06_case_A_watermill_s2_no_wharf'];
    const sB = byId['C07_case_B_wharf_s2_no_watermill'];
    const pA = planById['C06_case_A_watermill_s2_no_wharf'];
    const pB = planById['C07_case_B_wharf_s2_no_watermill'];
    // Both have sim zoneStages.river === 2
    assert.strictEqual(sA.snapshot.zoneStages.river, 2);
    assert.strictEqual(sB.snapshot.zoneStages.river, 2);
    assert.strictEqual(sA.snapshot.zoneProgress.river, 0.72);
    assert.strictEqual(sB.snapshot.zoneProgress.river, 0.72);
    // Case A: no wharf -> no cargo task, L2 safe downgrade to S1, L3 blocked
    assert.strictEqual(pA.zones.river.buildingSignals.hasHarborWharf, false);
    assert.strictEqual(pA.l3Harbor.dockCargoTaskStatus, 'FORBIDDEN_NO_WHARF');
    assert.strictEqual(pA.zones.river.renderedStage, 1);
    assert.strictEqual(pA.l3Harbor.allowed, false);
    // Case B: has wharf -> L2 S2 allowed, cargo task still DEMO_ONLY (snapshot lacks task field), L3 blocked because wonder=0
    assert.strictEqual(pB.zones.river.buildingSignals.hasHarborWharf, true);
    assert.strictEqual(pB.l3Harbor.dockCargoTaskStatus, 'DEMO_ONLY_NO_SIM_TASK_FIELD');
    assert.strictEqual(pB.zones.river.renderedStage, 2);
    assert.strictEqual(pB.l3Harbor.allowed, false);
  });

  check('5. River S1 with harbor_wharf (C08): buildingTiers has wharf yet stage=1 -> L2 stays S1, L3 blocked', () => {
    const p = planById['C08_river_s1_with_harbor_wharf'];
    assert.strictEqual(p.zones.river.simStage, 1);
    assert.strictEqual(p.zones.river.buildingSignals.hasHarborWharf, true);
    assert.strictEqual(p.zones.river.renderedStage, 1);
    assert.strictEqual(p.l3Harbor.allowed, false);
  });

  check('6. Wonder 0% / 1% / 25% / 75% / 100% complete: 1% catches wonderStage=0 + zoneStage=1, no premature gold dome', () => {
    const s1 = byId['C10_wonder_1pct'];
    assert.strictEqual(s1.snapshot.wonderStages.bronze, 0);
    assert.strictEqual(s1.snapshot.zoneStages.wonder_bronze, 1);
    assert.strictEqual(planById['C09_wonder_0pct'].zones.wonder_bronze.renderedStage, 0);
    assert.strictEqual(planById['C10_wonder_1pct'].zones.wonder_bronze.renderedStage, 1);
    assert.strictEqual(planById['C11_wonder_25pct'].zones.wonder_bronze.renderedStage, 1);
    assert.strictEqual(planById['C12_wonder_75pct'].zones.wonder_bronze.renderedStage, 1);
    assert.strictEqual(planById['C13_wonder_100pct_complete'].zones.wonder_bronze.renderedStage, 2);
    assert.strictEqual(byId['C13_wonder_100pct_complete'].stateSummary.projects.wonder_bronze.rank, 1);
    assert.strictEqual(byId['C13_wonder_100pct_complete'].stateSummary.projects.wonder_bronze.pct, 0);
    // L3 blocked for 0%/1%/25%/75%, allowed ONLY on 100% complete all-S2 positive case
    assert.strictEqual(planById['C09_wonder_0pct'].l3Harbor.allowed, false);
    assert.strictEqual(planById['C10_wonder_1pct'].l3Harbor.allowed, false);
    assert.strictEqual(planById['C11_wonder_25pct'].l3Harbor.allowed, false);
    assert.strictEqual(planById['C12_wonder_75pct'].l3Harbor.allowed, false);
    assert.strictEqual(planById['C13_wonder_100pct_complete'].l3Harbor.allowed, true);
  });

  check('7. Industry S0 / S1 lumber-only / S2 no-smelter (C14/C15/C16): zero premature furnace/glow/smoke', () => {
    for (const id of ['C14_river_s2_industry_s0', 'C15_river_s2_industry_s1_lumber_only', 'C16_river_s2_industry_s2_no_smelter']) {
      assert.strictEqual(planById[id].zones.industry.renderedStage, 0, `${id} must not render burning kiln/smelter`);
      assert.strictEqual(planById[id].l3Harbor.allowed, false, `${id} must block baked-furnace L3`);
    }
  });

  check('8. Center-Wonder conflict (C17/C18): preserves true sim stages, reports conflict, does NOT secretly upgrade center', () => {
    for (const id of ['C17_center_s0_wonder_s1_conflict', 'C18_center_s1_wonder_s2_conflict']) {
      const p = planById[id];
      const leg = legacyById[id];
      assert.ok(p.conflicts.length >= 1, `${id} must report dependency conflict`);
      assert.strictEqual(p.zones.center.renderedStage, p.zones.center.simStage, `${id} must not silently upgrade center`);
      assert.strictEqual(p.zones.wonder_bronze.renderedStage, 0, `${id} must safely fallback wonder layer`);
      assert.strictEqual(leg.legacyProxyStages.center, 2, `${id} legacy comparator must capture silent center->S2 bug`);
    }
  });

  check('9. Order invariance trio (C19 A->B, C20 B->A, C21 reload): byte-identical visual plan', () => {
    const j19 = JSON.stringify(planById['C19_order_AB']);
    const j20 = JSON.stringify(planById['C20_order_BA']);
    const j21 = JSON.stringify(planById['C21_order_reload']);
    assert.strictEqual(j19, j20);
    assert.strictEqual(j20, j21);
  });

  check('10. Uncovered V3 slots (C22) & Guard rejections (C23 aquatic, H01 malformed, H02 volcanic, H03 era 4)', () => {
    const p22 = planById['C22_academy_and_other_wonders'];
    assert.strictEqual(p22.uncoveredZones.academy.simStage, 2);
    assert.strictEqual(p22.uncoveredZones.wonder_stone.simStage, 2);
    assert.strictEqual(p22.uncoveredZones.wonder_iron.simStage, 1);
    assert.strictEqual(p22.zones.wonder_bronze.renderedStage, 0);
    assert.strictEqual(p22.sceneGuard.canRenderStyleEBronzeLand, false);

    for (const gid of ['C23_aquatic_ocean_bronze', 'H01_malformed_missing_fields', 'H02_unsupported_habitat_volcanic', 'H03_unsupported_era_future']) {
      assert.strictEqual(planById[gid].sceneGuard.canRenderStyleEBronzeLand, false, `${gid} must reject full Style E land scene`);
      assert.strictEqual(planById[gid].l3Harbor.allowed, false);
    }
  });

  const mappingTable = RESOLVER.getMappingTable();
  fs.writeFileSync(path.join(OUT_DIR, 'data/d1_mapping_table.json'), JSON.stringify(mappingTable, null, 2), 'utf8');
  fs.writeFileSync(path.join(OUT_DIR, 'data/d1_audit.json'), JSON.stringify({
    generatedAtUtc: new Date().toISOString(),
    totalSamples: data.samples.length,
    assertionsPassed: assertions.filter(a => a.pass).length,
    assertionsTotal: assertions.length,
    assertions,
    audited
  }, null, 2), 'utf8');

  console.log(`\nD1 Audit complete: ${assertions.length}/${assertions.length} assertions passed across ${data.samples.length} samples.`);
}

main();
