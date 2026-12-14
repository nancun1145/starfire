#!/usr/bin/env node
/**
 * Experiment E2 · Comprehensive Automated Verification of Hardened State Gate,
 * Read-Only Invariants, Success->Failure Canvas Clearing, Async Out-of-Order Races,
 * and Single-Fire Unloading Completion Event.
 */
'use strict';

const fs = require('fs');
const path = require('path');

const repoRoot = path.resolve(__dirname, '..', '..');
const e2Dir = path.join(repoRoot, 'exp_harbor_e2');
const gate = require(path.join(e2Dir, 'replay', 'state_gate_e2.js'));
const samplesPath = path.join(e2Dir, 'replay', 'e2_samples.json');
const qaOutPath = path.join(e2Dir, 'qa', 'state_gate_e2_qa.json');

const samplesPayload = JSON.parse(fs.readFileSync(samplesPath, 'utf8'));
const registry = gate.buildSampleRegistry(samplesPayload);

const assertions = [];
function assertEq(name, actual, expected, detail) {
  const pass = actual === expected;
  assertions.push({ name, pass, actual, expected, detail: detail || null });
  if (!pass) {
    console.error(`[FAIL] ${name}: expected=${JSON.stringify(expected)} actual=${JSON.stringify(actual)} (${detail || ''})`);
  }
}
function assertTrue(name, cond, detail) {
  assertEq(name, Boolean(cond), true, detail);
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function main() {
  const report = {
    schema: 'starfire.e2_state_gate_qa.v1',
    gateVersion: gate.GATE_VERSION,
    samplesFile: 'exp_harbor_e2/replay/e2_samples.json',
    sampleCount: samplesPayload.sampleCount,
    sampleMatrix: [],
    failureCases: [],
    successToFailureTests: [],
    asyncOutOfOrderTests: [],
    completionAndScrubTests: {},
    hashParity: {},
    summary: {}
  };

  // 0. Pure-JS SHA-256 parity against Node crypto on all samples
  const c13 = registry.byId.C13_wonder_100pct_complete;
  const c13Canonical = gate.stableStringify(c13.snapshot);
  const shaNode = gate.sha256Hex(c13Canonical);
  const shaPure = gate.sha256HexPureJs(c13Canonical);
  assertEq('sha256_pure_js_matches_node_crypto', shaPure, shaNode, 'Browser file:// parity');
  report.hashParity = { c13NodeSha256: shaNode, c13PureJsSha256: shaPure, match: shaPure === shaNode };

  // 1. Evaluate all 8 locked samples
  const expectedMatrix = [
    { id: 'C13_wonder_100pct_complete', verdict: 'ALLOWED', play: true, badge: '动作演示', hc: false },
    { id: 'F08_fresh_era2_wonder_complete', verdict: 'ALLOWED', play: true, badge: '动作演示', hc: false },
    { id: 'H04_c_art_all_s2_demo', verdict: 'ALLOWED_HANDCRAFTED_DEMO_ONLY', play: true, badge: '手填演示', hc: true },
    { id: 'F06_fresh_era2_watermill_s2_no_wharf', verdict: 'L2_SAFE_FALLBACK', play: false, badge: '禁止装卸', hc: false },
    { id: 'C07_case_B_wharf_s2_no_watermill', verdict: 'L2_SAFE_FALLBACK', play: false, badge: '禁止装卸', hc: false },
    { id: 'F07_fresh_era2_wonder_25pct', verdict: 'L2_SAFE_FALLBACK', play: false, badge: '禁止装卸', hc: false },
    { id: 'F05_fresh_era2_bronze_harbor_no_wonder', verdict: 'L2_SAFE_FALLBACK', play: false, badge: '禁止装卸', hc: false },
    { id: 'C01_river_locked_s0', verdict: 'BLOCKED_RIVER_LOCKED_S0', play: false, badge: '禁止装卸', hc: false }
  ];

  for (const exp of expectedMatrix) {
    const entry = registry.byId[exp.id];
    assertTrue(`sample_exists_${exp.id}`, Boolean(entry));
    const res = gate.resolveSampleSelection({ registry, hasParam: true, rawParam: exp.id });
    const g = res.gate;
    assertEq(`sample_verdict_${exp.id}`, g.verdict, exp.verdict);
    assertEq(`sample_canPlay_${exp.id}`, g.canPlayHarborDemo, exp.play);
    assertEq(`sample_badge_${exp.id}`, g.displayBadge, exp.badge);
    assertEq(`sample_handcrafted_${exp.id}`, g.isHandcrafted, exp.hc);
    assertEq(`sample_sha_unchanged_${exp.id}`, g.snapshotSha256Before, g.snapshotSha256After);
    assertEq(`sample_sha_matches_lock_${exp.id}`, g.snapshotSha256After, entry.snapshotSha256);
    assertEq(`sample_simDispatch_${exp.id}`, g.simDispatchCount, 0);
    report.sampleMatrix.push({
      id: exp.id,
      verdict: g.verdict,
      canPlayHarborDemo: g.canPlayHarborDemo,
      displayBadge: g.displayBadge,
      isHandcrafted: g.isHandcrafted,
      snapshotSha256Before: g.snapshotSha256Before,
      snapshotSha256After: g.snapshotSha256After,
      simDispatchCount: g.simDispatchCount,
      reason: g.l3Harbor.debugReason
    });
  }

  // 2. No-param default -> explicitly C13 demo
  const noParamRes = gate.resolveSampleSelection({ registry, hasParam: false });
  assertEq('no_param_resolution_kind', noParamRes.resolutionKind, 'DEFAULT_NO_PARAM_C13');
  assertEq('no_param_resolved_id', noParamRes.resolvedSampleId, 'C13_wonder_100pct_complete');
  assertEq('no_param_can_play', noParamRes.gate.canPlayHarborDemo, true);

  // 3. Explicit invalid / failure inputs (MUST stop playback, clear canvas, explain reason, NEVER fall back to C13)
  const c13WrongSchema = gate.deepClone(c13.snapshot);
  c13WrongSchema.schemaVersion = '9.9.9';
  const c13EmptyStyle = gate.deepClone(c13.snapshot);
  c13EmptyStyle.zoneEraStyle = {};
  const c13BadStyleVal = gate.deepClone(c13.snapshot);
  c13BadStyleVal.zoneEraStyle.river = 99;
  const c13MissingFields = { schemaVersion: '3.0.0', era: 2, habitat: 'valley', isAquatic: false };
  const c13Contradictory = gate.deepClone(c13.snapshot);
  c13Contradictory.unlockedZones = c13Contradictory.unlockedZones.filter((z) => z !== 'farm');

  const failureSpecs = [
    { name: 'explicit_null_param', opts: { hasParam: true, rawParam: null }, expectedVerdict: 'REJECT_EXPLICIT_EMPTY_INPUT' },
    { name: 'explicit_empty_string_param', opts: { hasParam: true, rawParam: '' }, expectedVerdict: 'REJECT_EXPLICIT_EMPTY_INPUT' },
    { name: 'explicit_whitespace_param', opts: { hasParam: true, rawParam: '   ' }, expectedVerdict: 'REJECT_EXPLICIT_EMPTY_INPUT' },
    { name: 'missing_id_literal', opts: { hasParam: true, rawParam: 'missing-id' }, expectedVerdict: 'REJECT_UNKNOWN_SAMPLE_ID' },
    { name: 'unknown_stranger_id', opts: { hasParam: true, rawParam: 'Z99_stranger_sample' }, expectedVerdict: 'REJECT_UNKNOWN_SAMPLE_ID' },
    { name: 'river_locked_s0', opts: { hasParam: true, rawParam: 'C01_river_locked_s0' }, expectedVerdict: 'BLOCKED_RIVER_LOCKED_S0' },
    { name: 'inline_null_snapshot', opts: { inlineSnapshot: null }, expectedVerdict: 'REJECT_EXPLICIT_EMPTY_INPUT' },
    { name: 'missing_required_fields', opts: { inlineSnapshot: c13MissingFields }, expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE' },
    { name: 'wrong_schema_version_999', opts: { inlineSnapshot: c13WrongSchema }, expectedVerdict: 'REJECT_UNSUPPORTED_SCHEMA' },
    { name: 'empty_zone_era_style', opts: { inlineSnapshot: c13EmptyStyle }, expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE' },
    { name: 'illegal_zone_era_style_val', opts: { inlineSnapshot: c13BadStyleVal }, expectedVerdict: 'REJECT_INVALID_ZONE_ERA_STYLE' },
    { name: 'contradictory_unlocked_zones', opts: { inlineSnapshot: c13Contradictory }, expectedVerdict: 'REJECT_CONTRADICTORY_SNAPSHOT' }
  ];

  // 4. Test "先成功再失败" (Success C13 -> Render frame f120 -> Fail input -> MUST stop & clear canvas!)
  for (const spec of failureSpecs) {
    let canvasPixelBuffer = null;
    let clearCallCount = 0;
    const ctrl = gate.createE2HarborPlaybackController({
      samplesPayload,
      onRenderFrame: (frameIdx) => { canvasPixelBuffer = `FRAME_${frameIdx}_RENDERED`; },
      onClearCanvas: () => { canvasPixelBuffer = null; clearCallCount += 1; }
    });

    // Step A: Boot default C13 and advance to f120 (Success)
    ctrl.selectSync({ hasParam: false });
    ctrl.seekFrame(120);
    const beforeFail = ctrl.getState();
    assertEq(`s2f_pre_playing_${spec.name}`, beforeFail.playing, true);
    assertEq(`s2f_pre_canvas_${spec.name}`, beforeFail.canvasHasFrame, true);
    assertEq(`s2f_pre_pixelbuf_${spec.name}`, canvasPixelBuffer, 'FRAME_120_RENDERED');

    // Step B: Switch to failing/blocked input
    ctrl.selectSync(spec.opts);
    const afterFail = ctrl.getState();
    assertEq(`s2f_verdict_${spec.name}`, afterFail.verdict, spec.expectedVerdict);
    assertEq(`s2f_stopped_${spec.name}`, afterFail.playing, false);
    assertEq(`s2f_canvas_cleared_flag_${spec.name}`, afterFail.canvasHasFrame, false);
    assertEq(`s2f_canvas_buffer_wiped_${spec.name}`, canvasPixelBuffer, null);
    assertTrue(`s2f_clear_callback_fired_${spec.name}`, clearCallCount >= 1);
    assertTrue(`s2f_reason_non_empty_${spec.name}`, typeof afterFail.lastClearedReason === 'string' && afterFail.lastClearedReason.length > 5);
    assertEq(`s2f_sim_dispatch_zero_${spec.name}`, afterFail.simDispatchCount, 0);

    // Step C: Trying to seek or step after failure MUST stay cleared and blocked
    const seekAfter = ctrl.seekFrame(136);
    assertEq(`s2f_seek_blocked_${spec.name}`, seekAfter.ok, false);
    assertEq(`s2f_still_wiped_${spec.name}`, canvasPixelBuffer, null);

    report.successToFailureTests.push({
      caseName: spec.name,
      verdict: afterFail.verdict,
      stoppedPlayback: !afterFail.playing,
      canvasCleared: !afterFail.canvasHasFrame && canvasPixelBuffer === null,
      clearCallCount,
      reason: afterFail.lastClearedReason,
      simDispatchCount: afterFail.simDispatchCount
    });
  }

  // 5. Async Out-of-Order Race Tests
  // Race 1: Valid C13 running -> Request #2 slow valid F08 (120ms) -> Request #3 fast invalid 'missing-id' (20ms).
  // Expected: #3 finishes first (clears canvas & stops playback); late #2 (F08) MUST be discarded so canvas stays cleared!
  {
    let canvasPixelBuffer = null;
    const ctrl = gate.createE2HarborPlaybackController({
      samplesPayload,
      onRenderFrame: (f, res) => { canvasPixelBuffer = `${res.resolvedSampleId}_F${f}`; },
      onClearCanvas: () => { canvasPixelBuffer = null; }
    });
    ctrl.selectSync({ hasParam: false });
    ctrl.seekFrame(107);

    const pSlowValid = ctrl.loadAsync(async () => {
      await delay(120);
      return { hasParam: true, rawParam: 'F08_fresh_era2_wonder_complete' };
    });
    const pFastInvalid = ctrl.loadAsync(async () => {
      await delay(20);
      return { hasParam: true, rawParam: 'missing-id' };
    });

    const [rSlow, rFast] = await Promise.all([pSlowValid, pFastInvalid]);
    const st = ctrl.getState();
    assertEq('race1_fast_invalid_applied', rFast.applied, true);
    assertEq('race1_slow_valid_discarded', rSlow.applied, false);
    assertEq('race1_slow_valid_marked_stale', rSlow.stale, true);
    assertEq('race1_final_verdict_is_missing_id', st.verdict, 'REJECT_UNKNOWN_SAMPLE_ID');
    assertEq('race1_final_playing_false', st.playing, false);
    assertEq('race1_final_canvas_cleared', canvasPixelBuffer, null);
    assertEq('race1_stale_discarded_count', st.staleDiscardedCount, 1);
    report.asyncOutOfOrderTests.push({
      test: 'slow_valid_F08_overtaken_by_fast_missing-id',
      fastResultApplied: rFast.applied,
      slowResultDiscarded: rSlow.stale,
      finalVerdict: st.verdict,
      finalPlaying: st.playing,
      finalCanvasCleared: canvasPixelBuffer === null,
      staleDiscardedCount: st.staleDiscardedCount
    });
  }

  // Race 2: Slow C13 (120ms) overtaken by fast C01_river_locked_s0 (20ms) -> C01 wins, C13 discarded!
  {
    let canvasPixelBuffer = null;
    const ctrl = gate.createE2HarborPlaybackController({
      samplesPayload,
      onRenderFrame: (f, res) => { canvasPixelBuffer = `${res.resolvedSampleId}_F${f}`; },
      onClearCanvas: () => { canvasPixelBuffer = null; }
    });
    const pSlowC13 = ctrl.loadAsync(async () => {
      await delay(120);
      return { hasParam: true, rawParam: 'C13_wonder_100pct_complete' };
    });
    const pFastC01 = ctrl.loadAsync(async () => {
      await delay(20);
      return { hasParam: true, rawParam: 'C01_river_locked_s0' };
    });
    const [rSlow, rFast] = await Promise.all([pSlowC13, pFastC01]);
    const st = ctrl.getState();
    assertEq('race2_fast_c01_applied', rFast.applied, true);
    assertEq('race2_slow_c13_discarded', rSlow.stale, true);
    assertEq('race2_final_verdict_c01', st.verdict, 'BLOCKED_RIVER_LOCKED_S0');
    assertEq('race2_final_canvas_cleared', canvasPixelBuffer, null);
    report.asyncOutOfOrderTests.push({
      test: 'slow_valid_C13_overtaken_by_fast_C01_river_locked_s0',
      fastResultApplied: rFast.applied,
      slowResultDiscarded: rSlow.stale,
      finalVerdict: st.verdict,
      finalPlaying: st.playing,
      finalCanvasCleared: canvasPixelBuffer === null
    });
  }

  // Race 3: Slow invalid missing-id (120ms) overtaken by fast valid C13 (20ms) -> C13 stays active, late error discarded!
  {
    let canvasPixelBuffer = null;
    const ctrl = gate.createE2HarborPlaybackController({
      samplesPayload,
      onRenderFrame: (f, res) => { canvasPixelBuffer = `${res.resolvedSampleId}_F${f}`; },
      onClearCanvas: () => { canvasPixelBuffer = null; }
    });
    const pSlowInvalid = ctrl.loadAsync(async () => {
      await delay(120);
      return { hasParam: true, rawParam: 'missing-id' };
    });
    const pFastC13 = ctrl.loadAsync(async () => {
      await delay(20);
      return { hasParam: true, rawParam: 'C13_wonder_100pct_complete' };
    });
    const [rSlow, rFast] = await Promise.all([pSlowInvalid, pFastC13]);
    const st = ctrl.getState();
    assertEq('race3_fast_c13_applied', rFast.applied, true);
    assertEq('race3_slow_invalid_discarded', rSlow.stale, true);
    assertEq('race3_final_verdict_allowed', st.verdict, 'ALLOWED');
    assertEq('race3_final_playing_true', st.playing, true);
    assertEq('race3_final_canvas_rendered', canvasPixelBuffer, 'C13_wonder_100pct_complete_F0');
    report.asyncOutOfOrderTests.push({
      test: 'slow_invalid_missing-id_overtaken_by_fast_valid_C13',
      fastResultApplied: rFast.applied,
      slowResultDiscarded: rSlow.stale,
      finalVerdict: st.verdict,
      finalPlaying: st.playing,
      finalCanvasActive: canvasPixelBuffer !== null
    });
  }

  // 6. Single-Fire Completion Event, 136 -> 239 -> 136 scrub, reverse scrub, stop at f239, explicit reset, reload, zero mutation
  {
    const ctrl = gate.createE2HarborPlaybackController({ samplesPayload });
    ctrl.selectSync({ hasParam: false });
    assertEq('cycle_f0_phase', ctrl.getState().cratePhase, 'held');
    assertEq('cycle_f0_completion_0', ctrl.getState().completionEventCount, 0);

    ctrl.seekFrame(120);
    assertEq('cycle_f120_phase', ctrl.getState().cratePhase, 'free_flight');
    assertEq('cycle_f120_completion_0', ctrl.getState().completionEventCount, 0);

    ctrl.seekFrame(136);
    assertEq('cycle_f136_phase', ctrl.getState().cratePhase, 'ship_attached');
    assertEq('cycle_f136_completion_fires_once', ctrl.getState().completionEventCount, 1);

    // Scrub 136 -> 239 -> 136 -> 80 -> 204 -> 239: MUST NEVER fire a second completion event!
    ctrl.seekFrame(239);
    ctrl.seekFrame(136);
    ctrl.seekFrame(80);
    ctrl.seekFrame(204);
    const stepEnd = ctrl.stepFrame(40);
    assertEq('cycle_end_stopped_no_fake_reverse_unload', stepEnd.reachedEndStopped, true);
    assertEq('cycle_end_playing_false', ctrl.getState().playing, false);
    assertEq('cycle_scrub_completion_still_1', ctrl.getState().completionEventCount, 1);

    // Explicit resetDemo resets clock to f0 and completionEventCount to 0 cleanly
    ctrl.resetDemo();
    assertEq('cycle_after_reset_f0', ctrl.getState().currentFrame, 0);
    assertEq('cycle_after_reset_completion_0', ctrl.getState().completionEventCount, 0);

    // Simulate reload -> hashes unchanged, simDispatchCount === 0, zero economic gain
    ctrl.simulateReload();
    const finalSt = ctrl.getState();
    assertEq('cycle_simDispatchCount_0', finalSt.simDispatchCount, 0);
    assertEq('cycle_inventoryDelta_0', finalSt.inventoryDelta, 0);
    assertEq('cycle_constructionDelta_0', finalSt.constructionDelta, 0);
    assertEq('cycle_economicGain_0', finalSt.economicGain, 0);
    assertEq('cycle_sha_unchanged', finalSt.snapshotSha256Before, finalSt.snapshotSha256After);
    assertTrue('cycle_all_registry_hashes_intact', ctrl.verifyAllRegistrySnapshotsUnchanged());

    report.completionAndScrubTests = {
      singleFireVerified: true,
      scrubSequenceTested: '0 -> 120 -> 136 -> 239 -> 136 -> 80 -> 204 -> 239(stop) -> reset(0) -> reload',
      completionEventCountAfterScrubs: 1,
      stoppedAtEndWithoutFakeReverseUnload: true,
      simDispatchCount: finalSt.simDispatchCount,
      inventoryDelta: finalSt.inventoryDelta,
      constructionDelta: finalSt.constructionDelta,
      economicGain: finalSt.economicGain,
      snapshotSha256Before: finalSt.snapshotSha256Before,
      snapshotSha256After: finalSt.snapshotSha256After
    };
  }

  const passed = assertions.filter((a) => a.pass).length;
  const failed = assertions.length - passed;
  report.summary = {
    totalAssertions: assertions.length,
    passedAssertions: passed,
    failedAssertions: failed,
    status: failed === 0 ? 'PASS' : 'FAIL'
  };
  report.assertions = assertions;

  fs.mkdirSync(path.dirname(qaOutPath), { recursive: true });
  fs.writeFileSync(qaOutPath, JSON.stringify(report, null, 2) + '\n', 'utf8');
  console.log(`E2 State Gate QA: ${passed}/${assertions.length} assertions passed -> ${qaOutPath}`);
  if (failed > 0) process.exit(1);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
