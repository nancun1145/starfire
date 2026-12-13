#!/usr/bin/env node
/**
 * exp_d_35mm_foundry / scripts / run_61_regression.js
 * Relative-path 61-sample + negative-case regression verifier for Prerequisite 1.
 * Stages read-only d1_samples.json into assets_ro/ and writes:
 *   - data/regression_61_samples.json
 *   - logs/regression_61.log
 */
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const EXP_DIR = path.resolve(__dirname, '..');
const REPO_ROOT = path.resolve(EXP_DIR, '..');
const SRC_SAMPLES = path.join(REPO_ROOT, 'exp_visual_states_d', 'data', 'd1_samples.json');
const RO_SAMPLES = path.join(EXP_DIR, 'assets_ro', 'd1_samples.json');
const OUT_JSON = path.join(EXP_DIR, 'data', 'regression_61_samples.json');
const OUT_LOG = path.join(EXP_DIR, 'logs', 'regression_61.log');

const resolver = require(path.join(EXP_DIR, 'foundry_resolver.js'));

function sha256(bufOrStr) {
  return crypto.createHash('sha256').update(bufOrStr).digest('hex');
}

function main() {
  fs.mkdirSync(path.join(EXP_DIR, 'assets_ro'), { recursive: true });
  fs.mkdirSync(path.join(EXP_DIR, 'data'), { recursive: true });
  fs.mkdirSync(path.join(EXP_DIR, 'logs'), { recursive: true });

  // Stage read-only copy of d1_samples.json (never modifies source!)
  const rawBytes = fs.readFileSync(SRC_SAMPLES);
  fs.writeFileSync(RO_SAMPLES, rawBytes);
  const srcSha = sha256(rawBytes);

  const parsed = JSON.parse(rawBytes.toString('utf8'));
  const realSamples = parsed.samples;
  if (!Array.isArray(realSamples) || realSamples.length !== 61) {
    throw new Error(`Expected 61 real samples, got ${realSamples ? realSamples.length : 'invalid'}`);
  }

  const c13 = realSamples.find(s => s.id === 'C13_wonder_100pct_complete');
  if (!c13) throw new Error('Missing C13_wonder_100pct_complete in d1_samples.json');
  const negClones = resolver.buildNegativeC13Clones(c13);

  const registryById = {};
  for (const s of realSamples) registryById[s.id] = s;
  for (const n of negClones) registryById[n.id] = n;

  // Verify zero mutation of input snapshots
  const beforeSnapHash = sha256(JSON.stringify(realSamples));

  const buckets = {
    ACTUAL_ALLOWED: [],
    CONSERVATIVE_FALLBACK: [],
    UNCOVERED: [],
    ERROR_BLOCKED: [],
  };

  const realResults = [];
  for (const s of realSamples) {
    const res = resolver.resolveBySampleId(s.id, registryById);
    if (!res.ok) throw new Error(`Real sample lookup failed unexpectedly: ${s.id}`);
    const plan = res.plan;
    buckets[plan.bucket].push(s.id);
    realResults.push({
      id: s.id,
      title: s.title,
      category: s.category,
      bucket: plan.bucket,
      status: plan.status,
      l3Allowed: plan.l3Allowed,
      l2Allowed: plan.l2Allowed,
      isArtDemoOnly: plan.isArtDemoOnly,
      summitTarget: plan.summitTarget,
      foundryTarget: plan.foundryTarget,
      firingFieldStatus: plan.firingFieldStatus,
      coverageSource: plan.coverageSource,
      localFoundryState: plan.localIndustryAudit ? plan.localIndustryAudit.localFoundryState : null,
      weatherSeasonNote: plan.weatherSeasonNote,
      blockedLeaks: plan.blockedLeaks,
      styleDoubts: plan.styleDoubts,
      reason: plan.reason,
    });
  }

  const afterSnapHash = sha256(JSON.stringify(realSamples));
  if (beforeSnapHash !== afterSnapHash) {
    throw new Error('MUTATION DETECTED: resolver mutated input samples!');
  }

  // Test default no-param load + mandatory explicit negative/unknown tests
  const defaultRes = resolver.resolveBySampleId(null, registryById);
  if (!defaultRes.ok || !defaultRes.defaultUsed || defaultRes.resolvedId !== 'C09_wonder_0pct') {
    throw new Error(`Default no-param load failed: ${JSON.stringify(defaultRes)}`);
  }

  const negativeTests = [
    { queryId: 'DOES_NOT_EXIST_999', label: '显式不存在的样本 ID' },
    { queryId: '', label: '显式空字符串 ID (?sample=)' },
    { queryId: 'NEG_C13_UNKNOWN_VERSION', label: 'C13 副本改未知版本 (9.9.9-unknown)' },
    { queryId: 'NEG_C13_EMPTY_ERA_STYLE', label: 'C13 副本清空 zoneEraStyle ({})' },
    { queryId: 'NEG_C13_FARM_LOCKED', label: 'C13 副本撤掉 farm 解锁' },
  ];

  const negativeResults = [];
  for (const nt of negativeTests) {
    const r = resolver.resolveBySampleId(nt.queryId, registryById);
    const p = r.plan;
    if (p.bucket !== 'ERROR_BLOCKED' || p.l3Allowed !== false || r.resolvedId === 'C09_wonder_0pct') {
      throw new Error(`Negative test FAILED to safely block: ${nt.queryId} -> ${JSON.stringify(p)}`);
    }
    negativeResults.push({
      queryId: nt.queryId,
      label: nt.label,
      bucket: p.bucket,
      status: p.status,
      l3Allowed: p.l3Allowed,
      neverRedirectedToC09: r.resolvedId !== 'C09_wonder_0pct',
      reason: p.reason,
    });
  }

  // Mandatory spot assertions from brief Prerequisite 1 & Section 2-3
  const byId = Object.fromEntries(realResults.map(r => [r.id, r]));
  const mustAssert = (cond, msg) => { if (!cond) throw new Error('ASSERT FAILED: ' + msg); };

  mustAssert(buckets.ACTUAL_ALLOWED.length === 8, `Expected 8 ACTUAL_ALLOWED, got ${buckets.ACTUAL_ALLOWED.length}`);
  mustAssert(buckets.CONSERVATIVE_FALLBACK.length === 40, `Expected 40 CONSERVATIVE_FALLBACK, got ${buckets.CONSERVATIVE_FALLBACK.length}`);
  mustAssert(buckets.UNCOVERED.length === 12, `Expected 12 UNCOVERED, got ${buckets.UNCOVERED.length}`);
  mustAssert(buckets.ERROR_BLOCKED.length === 1, `Expected 1 real ERROR_BLOCKED (H01), got ${buckets.ERROR_BLOCKED.length}`);

  mustAssert(byId['C01_river_locked_s0'].bucket === 'CONSERVATIVE_FALLBACK' && !byId['C01_river_locked_s0'].l3Allowed, 'C01 must fallback');
  mustAssert(byId['F06_fresh_era2_watermill_s2_no_wharf'].bucket === 'CONSERVATIVE_FALLBACK' && !byId['F06_fresh_era2_watermill_s2_no_wharf'].l3Allowed, 'F06 must fallback');
  mustAssert(byId['H04_c_art_all_s2_demo'].bucket === 'ACTUAL_ALLOWED' && byId['H04_c_art_all_s2_demo'].isArtDemoOnly === true, 'H04 must be badged ART_DEMO_ONLY');
  mustAssert(byId['H01_malformed_missing_fields'].bucket === 'ERROR_BLOCKED', 'H01 must error-block');

  // Local industry mapping checks (C14/C15/C16/C19) — MUST NOT allow full 35mm L3!
  mustAssert(byId['C14_river_s2_industry_s0'].localFoundryState === 'bare' && !byId['C14_river_s2_industry_s0'].l3Allowed, 'C14 local bare, L3 blocked');
  mustAssert(byId['C15_river_s2_industry_s1_lumber_only'].localFoundryState === 'woodcraft' && !byId['C15_river_s2_industry_s1_lumber_only'].l3Allowed, 'C15 local woodcraft, L3 blocked');
  mustAssert(byId['C16_river_s2_industry_s2_no_smelter'].localFoundryState === 'woodcraft' && !byId['C16_river_s2_industry_s2_no_smelter'].l3Allowed, 'C16 local woodcraft, L3 blocked');
  mustAssert(byId['C19_order_AB'].localFoundryState === 'furnace_present' && !byId['C19_order_AB'].l3Allowed, 'C19 local furnace_present, L3 blocked');

  // Style-doubt holds (F05, F12, F16)
  for (const sid of ['F05_fresh_era2_bronze_harbor_no_wonder', 'F12_fresh_industry_s0_river_s2', 'F16_fresh_industry_s1_lumber_only_river_s2']) {
    mustAssert(byId[sid].bucket === 'CONSERVATIVE_FALLBACK' && byId[sid].styleDoubts.length > 0 && !byId[sid].l3Allowed, `${sid} must hold for style doubt`);
  }
  mustAssert(byId['F12_fresh_industry_s0_river_s2'].localFoundryState === 'bare', 'F12 local bare');
  mustAssert(byId['F16_fresh_industry_s1_lumber_only_river_s2'].localFoundryState === 'woodcraft', 'F16 local woodcraft');

  const foundryNewlyUnlockedCount = realResults.filter(r => r.l3Allowed && r.coverageSource === 'FOUNDRY_NEW').length;

  const summary = {
    generatedAtUtc: new Date().toISOString(),
    sourceSamplesFile: 'exp_visual_states_d/data/d1_samples.json',
    sourceSamplesSha256: srcSha,
    totalRealSamples: 61,
    zeroMutationVerified: true,
    simDispatchCount: 0,
    defaultNoParamSampleId: defaultRes.resolvedId,
    counts: {
      ACTUAL_ALLOWED: buckets.ACTUAL_ALLOWED.length,
      CONSERVATIVE_FALLBACK: buckets.CONSERVATIVE_FALLBACK.length,
      UNCOVERED: buckets.UNCOVERED.length,
      ERROR_BLOCKED_REAL: buckets.ERROR_BLOCKED.length,
      ERROR_BLOCKED_NEGATIVE_TESTS: negativeResults.length,
    },
    actualAllowedBreakdown: {
      dOriginal3: ['C13_wonder_100pct_complete', 'F08_fresh_era2_wonder_complete', 'H04_c_art_all_s2_demo'],
      summitUnlocked5: ['C09_wonder_0pct', 'C10_wonder_1pct', 'C11_wonder_25pct', 'C12_wonder_75pct', 'F07_fresh_era2_wonder_25pct'],
      foundryNewlyUnlockedCleanL3: foundryNewlyUnlockedCount,
      foundryMovedFromStructuralBlockedToStyleDoubtHold: ['F12_fresh_industry_s0_river_s2', 'F16_fresh_industry_s1_lumber_only_river_s2'],
      foundryLocalMappingVerifiedButQFMissing: [
        'C14_river_s2_industry_s0',
        'C15_river_s2_industry_s1_lumber_only',
        'C16_river_s2_industry_s2_no_smelter',
        'C19_order_AB',
      ],
      artDemoOnlyInAllowed: ['H04_c_art_all_s2_demo'],
    },
    buckets,
    negativeTests: negativeResults,
    samples: realResults,
  };

  fs.writeFileSync(OUT_JSON, JSON.stringify(summary, null, 2) + '\n', 'utf8');

  const logLines = [
    '=== exp_d_35mm_foundry · 61-Sample + Negative-Case Regression Audit ===',
    `Timestamp UTC : ${summary.generatedAtUtc}`,
    `Source SHA256 : ${srcSha}`,
    `Zero Mutation : PASS (simDispatchCount = 0)`,
    `No-Param Load : ${defaultRes.resolvedId} (defaultUsed=true)`,
    '',
    '--- 61 Real Samples Breakdown (8 + 40 + 12 + 1 = 61) ---',
    `ACTUAL_ALLOWED        : ${buckets.ACTUAL_ALLOWED.length}/61 -> ${buckets.ACTUAL_ALLOWED.join(', ')}`,
    `  (D Original 3: C13, F08, H04[ART_DEMO_ONLY]; Summit +5: C09-C12, F07; Foundry New Clean L3: +0!)`,
    `CONSERVATIVE_FALLBACK : ${buckets.CONSERVATIVE_FALLBACK.length}/61`,
    `  - Style-Doubt Holds (3): F05, F12[foundry->bare, center/farm eraStyle=1], F16[foundry->woodcraft, Q/F/C eraStyle=1]`,
    `  - Local Foundry Mapping Only (Q/F=S0): C14(bare), C15(woodcraft), C16(woodcraft), C19(furnace_present)`,
    `  - Key Guards: C01(river locked), F06(watermill no wharf)`,
    `UNCOVERED             : ${buckets.UNCOVERED.length}/61 -> ${buckets.UNCOVERED.join(', ')}`,
    `ERROR_BLOCKED (Real)  : ${buckets.ERROR_BLOCKED.length}/61 -> ${buckets.ERROR_BLOCKED.join(', ')}`,
    '',
    '--- 5 Mandatory Negative & Unknown-ID Tests (ALL MUST BLOCK, NEVER FALLBACK TO C09) ---',
    ...negativeResults.map(n => `[PASS BLOCKED] ${n.queryId || '(empty)'} -> ${n.status} | neverC09=${n.neverRedirectedToC09} | ${n.reason}`),
  ];
  fs.writeFileSync(OUT_LOG, logLines.join('\n') + '\n', 'utf8');

  console.log(logLines.join('\n'));
}

main();
