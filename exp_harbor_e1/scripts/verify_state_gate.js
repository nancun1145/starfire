#!/usr/bin/env node
/**
 * Experiment E0/E1 · State Gate & Input Integrity Verifier
 *
 * Strictly writes ONLY exp_harbor_e1/records/state_gate_qa.json.
 * Verifies:
 *   1. All 7 locked real samples (exact D outcomes, SHA-256 parity with states_d, zero F05/C07 splicing).
 *   2. All 3 explicit in-memory C13 counterexamples + additional G1-G5 domain/bypass tests.
 *   3. Immutability across gate evaluation, repeated demo clock ticks, camera cuts, and simulated reloads.
 *   4. Pure-JS browser UMD parity (no Node crypto, simulated browser global).
 *   5. Staged assets & inputs.json integrity (30 byte-identical files, 3 pinned branches parity).
 */
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const vm = require('vm');

const REPO_ROOT = '/home/antigravity/nancun1145/starfire';
const E1_DIR = path.join(REPO_ROOT, 'exp_harbor_e1');
const STATES_D_SAMPLES = '/home/antigravity/worktrees/states_d/exp_visual_states_d/data/d1_samples.json';

const GATE = require(path.join(E1_DIR, 'state_gate.js'));

const assertions = [];

function check(name, cond, detail) {
  assertions.push({
    name,
    passed: Boolean(cond),
    detail: detail === undefined ? null : detail
  });
  if (!cond) {
    console.error(`[FAIL] ${name}`, detail || '');
  }
}

function sha256File(p) {
  return crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
}

function main() {
  const e1SamplesPath = path.join(E1_DIR, 'data', 'e1_samples.json');
  const inputsPath = path.join(E1_DIR, 'records', 'inputs.json');
  const e1Doc = JSON.parse(fs.readFileSync(e1SamplesPath, 'utf8'));
  const d1Doc = JSON.parse(fs.readFileSync(STATES_D_SAMPLES, 'utf8'));
  const inputsDoc = JSON.parse(fs.readFileSync(inputsPath, 'utf8'));

  const d1ById = Object.fromEntries(d1Doc.samples.map(s => [s.id, s]));
  const e1ById = Object.fromEntries(e1Doc.samples.map(s => [s.id, s]));

  // --- 0. Verify browser UMD load & pure-JS SHA-256 parity ---
  const gateSrc = fs.readFileSync(path.join(E1_DIR, 'state_gate.js'), 'utf8');
  const browserSandbox = { globalThis: null, TextEncoder };
  browserSandbox.globalThis = browserSandbox;
  vm.runInNewContext(gateSrc, browserSandbox, { filename: 'state_gate.js' });
  const BROWSER_GATE = browserSandbox.STARFIRE_E1_STATE_GATE;
  check('umd_browser_loads_without_node', Boolean(BROWSER_GATE && typeof BROWSER_GATE.evaluateSnapshot === 'function'));

  // --- 1. Verify all 7 locked samples & exact D outcomes ---
  const expectedRealSamples = [
    {
      id: 'C13_wonder_100pct_complete',
      verdict: 'ALLOWED',
      canRenderL2: true,
      canEnterL3: true,
      canPlayHarborDemo: true,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: '动作演示'
    },
    {
      id: 'F08_fresh_era2_wonder_complete',
      verdict: 'ALLOWED',
      canRenderL2: true,
      canEnterL3: true,
      canPlayHarborDemo: true,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: '动作演示'
    },
    {
      id: 'H04_c_art_all_s2_demo',
      verdict: 'ALLOWED_HANDCRAFTED_DEMO_ONLY',
      canRenderL2: true,
      canEnterL3: true,
      canPlayHarborDemo: true,
      isHandcrafted: true,
      engineVerified: false,
      demoModeTag: '动作演示'
    },
    {
      id: 'F06_fresh_era2_watermill_s2_no_wharf',
      verdict: 'L2_SAFE_FALLBACK',
      canRenderL2: true,
      canEnterL3: false,
      canPlayHarborDemo: false,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: null
    },
    {
      id: 'C07_case_B_wharf_s2_no_watermill',
      verdict: 'L2_SAFE_FALLBACK',
      canRenderL2: true,
      canEnterL3: false,
      canPlayHarborDemo: false,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: null
    },
    {
      id: 'F07_fresh_era2_wonder_25pct',
      verdict: 'L2_SAFE_FALLBACK',
      canRenderL2: true,
      canEnterL3: false,
      canPlayHarborDemo: false,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: null
    },
    {
      id: 'F05_fresh_era2_bronze_harbor_no_wonder',
      verdict: 'L2_SAFE_FALLBACK',
      canRenderL2: true,
      canEnterL3: false,
      canPlayHarborDemo: false,
      isHandcrafted: false,
      engineVerified: true,
      demoModeTag: null
    }
  ];

  check('locked_sample_count_is_7', e1Doc.samples.length === 7, { count: e1Doc.samples.length });

  const realSampleResults = [];
  for (const exp of expectedRealSamples) {
    const entry = e1ById[exp.id];
    const d1Entry = d1ById[exp.id];
    check(`sample_present:${exp.id}`, Boolean(entry && d1Entry));

    const shaNode = GATE.computeSnapshotSha256(entry.snapshot);
    const shaPure = GATE.sha256HexPureJs(GATE.stableStringify(entry.snapshot));
    const shaBrowser = BROWSER_GATE.computeSnapshotSha256(entry.snapshot);

    check(`sha256_matches_states_d:${exp.id}`, shaNode === d1Entry.snapshotSha256 && shaNode === entry.snapshotSha256, {
      node: shaNode,
      statesD: d1Entry.snapshotSha256
    });
    check(`sha256_purejs_browser_parity:${exp.id}`, shaPure === shaNode && shaBrowser === shaNode, {
      node: shaNode,
      pureJs: shaPure,
      browser: shaBrowser
    });

    // Evaluate with frozen snapshot to also verify zero mutation
    const frozenSnap = GATE.makeFrozenCopy(entry.snapshot);
    const res = GATE.evaluateSample(Object.assign({}, entry, { snapshot: frozenSnap }));
    const resBrowser = BROWSER_GATE.evaluateSample(entry);

    check(`verdict:${exp.id}`, res.verdict === exp.verdict && resBrowser.verdict === exp.verdict, {
      expected: exp.verdict,
      actual: res.verdict,
      browser: resBrowser.verdict
    });
    check(`flags:${exp.id}`,
      res.canRenderL2 === exp.canRenderL2 &&
      res.canEnterL3 === exp.canEnterL3 &&
      res.canPlayHarborDemo === exp.canPlayHarborDemo &&
      res.isHandcrafted === exp.isHandcrafted &&
      res.engineVerified === exp.engineVerified &&
      res.l3Harbor.demoModeTag === exp.demoModeTag &&
      res.snapshotSha256VerifiedUnchanged === true &&
      res.demoPolicy.hasWharfImpliesShipping === false &&
      res.demoPolicy.snapshotHasShippingTaskFields === false &&
      res.demoPolicy.simReleaseLabel === 'V3.2' &&
      res.demoPolicy.snapshotSchemaVersion === '3.0.0',
      {
        canRenderL2: res.canRenderL2,
        canEnterL3: res.canEnterL3,
        canPlayHarborDemo: res.canPlayHarborDemo,
        isHandcrafted: res.isHandcrafted,
        engineVerified: res.engineVerified,
        demoModeTag: res.l3Harbor.demoModeTag
      }
    );

    // Run full read-only session lifecycle: cut -> 240 ticks (10s) -> cutToL2 -> cut -> reload
    const sess = GATE.createReadOnlySession(entry.snapshot, entry, 10.0);
    const cut1 = sess.cutToHarborDemo();
    let tickAdvancedCount = 0;
    for (let i = 0; i < 240; i++) {
      const tr = sess.tickDemoClock(1 / 24);
      if (tr.advanced) tickAdvancedCount += 1;
    }
    const backL2 = sess.cutToL2();
    const cut2 = sess.cutToHarborDemo();
    const rel = sess.simulateReload();
    const integrity = sess.verifyIntegrity();

    check(`session_lifecycle:${exp.id}`,
      cut1.ok === exp.canPlayHarborDemo &&
      cut2.ok === exp.canPlayHarborDemo &&
      (exp.canPlayHarborDemo ? tickAdvancedCount === 240 : tickAdvancedCount === 0) &&
      backL2.activeCamera === 'L2' &&
      rel.ok === true &&
      rel.reloadedSha256 === shaNode &&
      rel.snapshotSha256After === shaNode &&
      integrity.ok === true &&
      integrity.simDispatchCount === 0,
      {
        cut1Ok: cut1.ok,
        tickAdvancedCount,
        reloadedSha256: rel.reloadedSha256,
        simDispatchCount: integrity.simDispatchCount
      }
    );

    realSampleResults.push({
      id: exp.id,
      category: entry.category,
      e1Role: entry.e1Role,
      snapshotSha256: shaNode,
      verdict: res.verdict,
      canRenderL2: res.canRenderL2,
      canEnterL3: res.canEnterL3,
      canPlayHarborDemo: res.canPlayHarborDemo,
      isHandcrafted: res.isHandcrafted,
      engineVerified: res.engineVerified,
      demoModeTag: res.l3Harbor.demoModeTag,
      riverRenderedStage: res.zones.river.renderedStage,
      wonderRenderedStage: res.zones.wonder_bronze.renderedStage,
      blockedLeaks: res.l3Harbor.blockedLeaks,
      sessionVerified: {
        ticksRun: 240,
        ticksAdvanced: tickAdvancedCount,
        reloadSha256Unchanged: rel.reloadedSha256 === shaNode,
        simDispatchCount: integrity.simDispatchCount
      }
    });
  }

  // Specific Experiment D nuance checks on the 4 L2 fallbacks & H04
  const resF06 = GATE.evaluateSample(e1ById.F06_fresh_era2_watermill_s2_no_wharf);
  check('f06_watermill_river_fallback_s1_no_wharf',
    resF06.zones.river.simStage === 2 &&
    resF06.zones.river.renderedStage === 1 &&
    resF06.zones.river.status === 'SAFE_FALLBACK' &&
    resF06.zones.river.buildingSignals.hasHarborWharf === false &&
    resF06.zones.river.buildingSignals.hasWatermill === true
  );

  const resC07 = GATE.evaluateSample(e1ById.C07_case_B_wharf_s2_no_watermill);
  check('c07_wharf_s2_missing_farm_industry_quarry_wonder',
    resC07.zones.river.renderedStage === 2 &&
    resC07.zones.farm.renderedStage === 0 &&
    resC07.zones.industry.renderedStage === 0 &&
    resC07.zones.quarry.renderedStage === 0 &&
    resC07.zones.wonder_bronze.renderedStage === 0
  );

  const resF07 = GATE.evaluateSample(e1ById.F07_fresh_era2_wonder_25pct);
  check('f07_wonder_25pct_s1_under_construction',
    resF07.zones.wonder_bronze.renderedStage === 1 &&
    resF07.zones.wonder_bronze.buildPhase === 'UNDER_CONSTRUCTION' &&
    resF07.zones.wonder_bronze.wonderStage04 === 1
  );

  const resF05 = GATE.evaluateSample(e1ById.F05_fresh_era2_bronze_harbor_no_wonder);
  check('f05_harbor_s2_no_wonder_zone_era_style_1_allowed_in_l2',
    resF05.zones.river.renderedStage === 2 &&
    resF05.zones.wonder_bronze.renderedStage === 0 &&
    resF05.zones.farm.simEraStyle === 1 &&
    resF05.zones.farm.renderedStage === 2
  );

  // H04 handcrafted detection even when sampleMeta is omitted
  const resH04NoMeta = GATE.evaluateSnapshot(e1ById.H04_c_art_all_s2_demo.snapshot);
  check('h04_handcrafted_detected_without_meta',
    resH04NoMeta.verdict === 'ALLOWED_HANDCRAFTED_DEMO_ONLY' &&
    resH04NoMeta.isHandcrafted === true &&
    resH04NoMeta.engineVerified === false
  );

  // --- 2. Explicit zero-splicing check between F05 and C07 ---
  const f05Sha = e1ById.F05_fresh_era2_bronze_harbor_no_wonder.snapshotSha256;
  const c07Sha = e1ById.C07_case_B_wharf_s2_no_watermill.snapshotSha256;
  check('no_splicing_f05_vs_c07',
    f05Sha !== c07Sha &&
    f05Sha === d1ById.F05_fresh_era2_bronze_harbor_no_wonder.snapshotSha256 &&
    c07Sha === d1ById.C07_case_B_wharf_s2_no_watermill.snapshotSha256 &&
    e1ById.F05_fresh_era2_bronze_harbor_no_wonder.snapshot.zoneStages.farm === 2 &&
    e1ById.C07_case_B_wharf_s2_no_watermill.snapshot.zoneStages.farm === 0,
    { f05Sha, c07Sha }
  );

  // --- 3. Explicit in-memory C13 counterexamples (a, b, c) + extra G1-G5 tests ---
  const c13Orig = e1ById.C13_wonder_100pct_complete.snapshot;
  const c13OrigSha = GATE.computeSnapshotSha256(c13Orig);

  const counterexampleCases = [
    {
      id: 'CE_a1_schemaVersion_2_9_0',
      group: 'G1_schemaVersion',
      mutate: s => { s.schemaVersion = '2.9.0'; },
      expectedVerdict: 'REJECT_UNSUPPORTED_SCHEMA',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_a2_schemaVersion_9_9_9',
      group: 'G1_schemaVersion',
      mutate: s => { s.schemaVersion = '9.9.9'; },
      expectedVerdict: 'REJECT_UNSUPPORTED_SCHEMA',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_b1_zoneEraStyle_empty',
      group: 'G2_zoneEraStyle',
      mutate: s => { s.zoneEraStyle = {}; },
      expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_b2_zoneEraStyle_river_99',
      group: 'G2_zoneEraStyle',
      mutate: s => { s.zoneEraStyle.river = 99; },
      expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_b3_zoneEraStyle_river_3_not_era2_art',
      group: 'G2_zoneEraStyle',
      mutate: s => { s.zoneEraStyle.river = 3; },
      expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_b4_zoneEraStyle_river_1_blocks_l3_only',
      group: 'G2_zoneEraStyle',
      mutate: s => { s.zoneEraStyle.river = 1; },
      expectedVerdict: 'L2_SAFE_FALLBACK',
      expectedCanRenderL2: true,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_c1_remove_farm_from_unlockedZones',
      group: 'G3_unlock_contradiction',
      mutate: s => { s.unlockedZones = s.unlockedZones.filter(z => z !== 'farm'); },
      expectedVerdict: 'REJECT_CONTRADICTORY_SNAPSHOT',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_c2_remove_river_from_unlockedZones',
      group: 'G3_unlock_contradiction',
      mutate: s => { s.unlockedZones = s.unlockedZones.filter(z => z !== 'river'); },
      expectedVerdict: 'REJECT_CONTRADICTORY_SNAPSHOT',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_c3_remove_wonder_bronze_from_unlockedZones',
      group: 'G3_unlock_contradiction',
      mutate: s => { s.unlockedZones = s.unlockedZones.filter(z => z !== 'wonder_bronze'); },
      expectedVerdict: 'REJECT_CONTRADICTORY_SNAPSHOT',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_g4_zoneStages_out_of_range',
      group: 'G4_domain_validation',
      mutate: s => { s.zoneStages.farm = 3; },
      expectedVerdict: 'REJECT_MALFORMED',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_g4_zoneProgress_out_of_range',
      group: 'G4_domain_validation',
      mutate: s => { s.zoneProgress.river = 1.25; },
      expectedVerdict: 'REJECT_MALFORMED',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_g4_wonderStages_bronze_out_of_range',
      group: 'G4_domain_validation',
      mutate: s => { s.wonderStages.bronze = 5; },
      expectedVerdict: 'REJECT_MALFORMED',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    },
    {
      id: 'CE_g4_buildingTiers_negative',
      group: 'G4_domain_validation',
      mutate: s => { s.buildingTiers.harbor_wharf = -1; },
      expectedVerdict: 'REJECT_MALFORMED',
      expectedCanRenderL2: false,
      expectedCanPlayDemo: false
    }
  ];

  const counterexampleResults = [];
  for (const ce of counterexampleCases) {
    const mutated = GATE.deepClone(c13Orig);
    ce.mutate(mutated);
    const mutatedSha = GATE.computeSnapshotSha256(mutated);
    const res = GATE.evaluateSnapshot(mutated);
    const resBrowser = BROWSER_GATE.evaluateSnapshot(mutated);

    // Also test read-only session blocks playback and keeps snapshot hash unchanged
    const sess = GATE.createReadOnlySession(mutated, null, 10.0);
    const cutRes = sess.cutToHarborDemo();
    const tickRes = sess.tickDemoClock(0.5);
    const relRes = sess.simulateReload();

    check(`counterexample:${ce.id}`,
      res.verdict === ce.expectedVerdict &&
      resBrowser.verdict === ce.expectedVerdict &&
      res.canRenderL2 === ce.expectedCanRenderL2 &&
      res.canEnterL3 === false &&
      res.canPlayHarborDemo === ce.expectedCanPlayDemo &&
      cutRes.ok === false &&
      tickRes.advanced === false &&
      relRes.reloadedSha256 === mutatedSha &&
      res.snapshotSha256VerifiedUnchanged === true,
      {
        expectedVerdict: ce.expectedVerdict,
        actualVerdict: res.verdict,
        canRenderL2: res.canRenderL2,
        canPlayHarborDemo: res.canPlayHarborDemo,
        reason: res.sceneGuard.reason
      }
    );

    counterexampleResults.push({
      id: ce.id,
      group: ce.group,
      mutatedSnapshotSha256: mutatedSha,
      verdict: res.verdict,
      canRenderL2: res.canRenderL2,
      canEnterL3: res.canEnterL3,
      canPlayHarborDemo: res.canPlayHarborDemo,
      reason: res.sceneGuard.reason,
      validationErrors: res.sceneGuard.validationErrors,
      contradictions: res.sceneGuard.contradictions,
      cutBlocked: !cutRes.ok,
      tickBlocked: !tickRes.advanced,
      reloadSha256Unchanged: relRes.reloadedSha256 === mutatedSha
    });
  }

  // Verify C13 original in-memory object was NEVER mutated while generating counterexamples
  check('c13_original_untouched_after_counterexamples',
    GATE.computeSnapshotSha256(c13Orig) === c13OrigSha,
    { sha: c13OrigSha }
  );

  // --- 4. G5 Debug bypass resistance test ---
  const bypassAttempt = {
    bypassGate: true,
    forceL3: true,
    allowRawMatrixStress: true,
    allowEra1S1Preview: true
  };
  const f06Bypass = GATE.evaluateSnapshot(e1ById.F06_fresh_era2_watermill_s2_no_wharf.snapshot, bypassAttempt);
  const badSchemaCopy = GATE.deepClone(c13Orig);
  badSchemaCopy.schemaVersion = '9.9.9';
  const badSchemaBypass = GATE.evaluateSnapshot(badSchemaCopy, bypassAttempt);
  check('g5_debug_bypass_flags_ignored',
    f06Bypass.verdict === 'L2_SAFE_FALLBACK' &&
    f06Bypass.canPlayHarborDemo === false &&
    f06Bypass.ignoredBypassKeys.length === 4 &&
    badSchemaBypass.verdict === 'REJECT_UNSUPPORTED_SCHEMA' &&
    badSchemaBypass.canPlayHarborDemo === false &&
    badSchemaBypass.ignoredBypassKeys.length === 4,
    {
      f06Verdict: f06Bypass.verdict,
      badSchemaVerdict: badSchemaBypass.verdict,
      ignoredBypassKeys: f06Bypass.ignoredBypassKeys
    }
  );

  // --- 5. Verify inputs.json & all 30 staged files byte-for-byte ---
  let stagedVerifiedCount = 0;
  for (const item of inputsDoc.stagedAssets) {
    const absPath = path.join(E1_DIR, item.stagedPath);
    if (fs.existsSync(absPath) && sha256File(absPath) === item.sha256) {
      stagedVerifiedCount += 1;
    }
  }
  const allBranchesMatch = ['exp/visual-states-d', 'exp/harbor-review-c', 'exp/anim-component-lab'].every(
    b => inputsDoc.branchParity[b] &&
      inputsDoc.branchParity[b].matchesPinned === true &&
      inputsDoc.branchParity[b].subsequentFixesFound === false
  );
  check('staged_assets_30_byte_identical',
    inputsDoc.stagedAssetCount === 30 && stagedVerifiedCount === 30,
    { expected: 30, verified: stagedVerifiedCount }
  );
  check('pinned_branches_remote_parity_zero_subsequent_fixes', allBranchesMatch, inputsDoc.branchParity);

  const passedCount = assertions.filter(a => a.passed).length;
  const failedCount = assertions.length - passedCount;

  const qaReport = {
    schema: 'starfire-e1-state-gate-qa-1.0',
    generatedAtUtc: new Date().toISOString(),
    gateVersion: GATE.GATE_VERSION,
    simReleaseLabel: GATE.SIM_RELEASE_LABEL,
    supportedSchemaVersions: [...GATE.SUPPORTED_SCHEMA_VERSIONS],
    summary: {
      totalAssertions: assertions.length,
      passedAssertions: passedCount,
      failedAssertions: failedCount,
      allPassed: failedCount === 0
    },
    realSamples: realSampleResults,
    counterexamples: counterexampleResults,
    noSplicingAudit: {
      f05SnapshotSha256: f05Sha,
      c07SnapshotSha256: c07Sha,
      distinctAndLockedIndividually: f05Sha !== c07Sha
    },
    inputsAudit: {
      stagedAssetCount: inputsDoc.stagedAssetCount,
      stagedVerifiedCount,
      stagedTotalBytes: inputsDoc.stagedTotalBytes,
      referenceSourceFileCount: inputsDoc.referenceSourceFileCount,
      allPinnedBranchesMatchRemote: allBranchesMatch
    },
    assertions
  };

  const outPath = path.join(E1_DIR, 'records', 'state_gate_qa.json');
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, JSON.stringify(qaReport, null, 2) + '\n', 'utf8');

  console.log(`[QA] Assertions: ${passedCount}/${assertions.length} passed (${failedCount} failed) -> ${outPath}`);
  if (failedCount > 0) {
    process.exit(1);
  }
}

main();
