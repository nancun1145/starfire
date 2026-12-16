/**
 * Starfire Experiment H5d (04-H5d-CoastSwapAndStateSync) — Real-Device GPU Benchmark Validator,
 * Side-by-Side Comparison Engine & H5d Diagnostics Enrichment.
 *
 * UMD module exposing `window.H5dBenchCompare` (browser) and `module.exports` (Node unit tests).
 *
 * Strict invariants:
 *   1. Never modifies unmodified `window.H5cGpuBench` — wraps `H5cGpuBench.runSuite(player, opts)`
 *      while keeping `schemaVersion: 'h5c_gpu_bench_report_v1'` 100% forward-compatible.
 *   2. `validateBenchReport(raw)` enforces strict schema, numeric finiteness, all 7 required
 *      scenario IDs across BOTH Method A (`frameIntervals_raf_continuous`) and Method B
 *      (`frameIntervals_readpixels_sync_h5b_matched`), AND an anti-spoofing guard rejecting any
 *      report claiming `hardware_gpu` / `realHardwareGpuTested: true` with a software rasterizer
 *      or empty/generic renderer string.
 *   3. `compareReports(baselineReport, importedReport)` computes side-by-side metrics across all 7
 *      scenarios, physical canvas pixel ratio (e.g. 2560x1313 vs 1280x720 = 3.65x), raw Sync
 *      speedup, pixel-normalized speedup, shaderCompileMs deltas, paired RingAuto deltas (including
 *      TimerQuery GPU p50 when available), and explicit honest `hardwareCoverage`.
 */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  if (typeof module === 'object' && module && typeof module.exports === 'object') {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.H5dBenchCompare = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function (root) {
  'use strict';

  var EXPECTED_SCHEMA = 'h5c_gpu_bench_report_v1';

  var VALID_BACKEND_CLASSES = Object.freeze([
    'hardware_gpu',
    'software_swiftshader',
    'unknown',
  ]);

  var REQUIRED_SCENARIO_IDS = Object.freeze([
    'tier0_coast_shot1',
    'tier1_global_u0',
    'tier2_approach_1800m',
    'tier3_overview_t1p0',
    'tier3_crossing_t4p8_ringOff',
    'tier3_crossing_t4p8_ringAuto',
    'tier3_docked_t9p6',
  ]);

  var SCENARIO_SHORT_LABELS = Object.freeze({
    tier0_coast_shot1: 'T0 Coast S1',
    tier1_global_u0: 'T1 Global u0',
    tier2_approach_1800m: 'T2 1800m',
    tier3_overview_t1p0: 'T3 Ov t=1.0',
    tier3_crossing_t4p8_ringOff: 'T3 4.8 Off',
    tier3_crossing_t4p8_ringAuto: 'T3 4.8 Auto',
    tier3_docked_t9p6: 'T3 Dock 9.6',
  });

  // Must remain consistent with H5cGpuBench software & generic-only patterns
  var SOFTWARE_RENDERER_PATTERN =
    /swiftshader|llvmpipe|lavapipe|softpipe|mesa\s*software|microsoft\s*basic\s*render\s*driver|google\s*swiftshader|software\s*rasterizer|warp\s*software|subzero|virtualbox|vmware\s*svga/i;

  var GENERIC_ONLY_RENDERER_PATTERN =
    /^(webgl(\s*2\.0)?|mozilla|webkit\s*webgl|angle|mesa|opengl|gpu|unknown|generic|null|undefined|n\/a|-)$/i;

  function round2(v) {
    return Number((Number(v) || 0).toFixed(2));
  }

  function round3(v) {
    return Number((Number(v) || 0).toFixed(3));
  }

  function round4(v) {
    return Number((Number(v) || 0).toFixed(4));
  }

  function isFiniteNumber(v) {
    return typeof v === 'number' && isFinite(v);
  }

  function isPositiveFinite(v) {
    return typeof v === 'number' && isFinite(v) && v > 0;
  }

  function isNonNegativeFinite(v) {
    return typeof v === 'number' && isFinite(v) && v >= 0;
  }

  function parsePhysicalDimensions(report) {
    var env = (report && report.environment && typeof report.environment === 'object') ? report.environment : {};
    var bc = (report && report.backendClassification && typeof report.backendClassification === 'object')
      ? report.backendClassification
      : {};

    var w = isPositiveFinite(env.canvasPhysicalWidth) ? Math.round(env.canvasPhysicalWidth) : 0;
    var h = isPositiveFinite(env.canvasPhysicalHeight) ? Math.round(env.canvasPhysicalHeight) : 0;

    if (!w || !h) {
      var pxStr = String(bc.canvasPhysicalPx || env.canvasPhysicalPx || '').trim();
      var m = pxStr.match(/^(\d+)\s*[x×]\s*(\d+)$/i);
      if (m) {
        w = parseInt(m[1], 10);
        h = parseInt(m[2], 10);
      }
    }

    if (!w || !h) {
      w = 1280;
      h = 720;
    }

    return {
      width: w,
      height: h,
      pxLabel: w + 'x' + h,
      pixelCount: w * h,
    };
  }

  function extractPlanetOrbitBootCompileMs(report) {
    var sc = (report && report.shaderCompileMs && typeof report.shaderCompileMs === 'object')
      ? report.shaderCompileMs
      : ((report && report.shaderCompile) || {});
    var list = Array.isArray(sc.capturedPlayerBootPipelines) ? sc.capturedPlayerBootPipelines : [];
    for (var i = 0; i < list.length; i++) {
      var item = list[i];
      if (item && item.label === 'planet_orbit_h5b' && isNonNegativeFinite(item.compileAndLinkMs)) {
        return round3(item.compileAndLinkMs);
      }
    }
    return null;
  }

  function indexScenarioArray(arr) {
    var map = {};
    if (!Array.isArray(arr)) return map;
    for (var i = 0; i < arr.length; i++) {
      var row = arr[i];
      if (!row || typeof row !== 'object') continue;
      var sid = row.scenarioId || row.id;
      if (typeof sid === 'string' && sid) {
        map[sid] = row;
      }
    }
    return map;
  }

  function medianOf(nums) {
    if (!Array.isArray(nums) || nums.length === 0) return 0;
    var s = nums.slice().sort(function (a, b) { return a - b; });
    var mid = s.length >> 1;
    if (s.length % 2 === 1) return s[mid];
    return (s[mid - 1] + s[mid]) * 0.5;
  }

  /**
   * Strict validator & anti-spoofing guard for `h5c_gpu_bench_report_v1` JSON.
   *
   * Accepts either an already-parsed object or a raw JSON string.
   * Returns `{ ok: true, report, summary }` or `{ ok: false, errorCode, reasons }`.
   */
  function validateBenchReport(raw) {
    var obj = raw;
    if (typeof raw === 'string') {
      try {
        obj = JSON.parse(raw);
      } catch (err) {
        return {
          ok: false,
          errorCode: 'INVALID_JSON',
          reasons: ['Failed to parse JSON: ' + String(err && err.message ? err.message : err)],
        };
      }
    }

    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
      return {
        ok: false,
        errorCode: 'INVALID_STRUCTURE',
        reasons: ['Benchmark report must be a non-null JSON object.'],
      };
    }

    var reasons = [];
    var errorCode = null;

    function addErr(code, msg) {
      if (!errorCode) errorCode = code;
      reasons.push(msg);
    }

    // 1. Schema version check
    var schemaVer = obj.schemaVersion;
    var schemaLegacy = obj.schema;
    var hasValidSchema = (schemaVer === EXPECTED_SCHEMA) || (schemaLegacy === EXPECTED_SCHEMA);
    if (!hasValidSchema) {
      addErr(
        'INVALID_SCHEMA',
        'Expected schemaVersion/schema "' + EXPECTED_SCHEMA + '", got schemaVersion="' +
        String(schemaVer) + '", schema="' + String(schemaLegacy) + '".'
      );
    } else if (schemaVer && schemaLegacy && schemaVer !== schemaLegacy) {
      addErr(
        'INVALID_SCHEMA',
        'Conflicting schema ("' + schemaLegacy + '") and schemaVersion ("' + schemaVer + '").'
      );
    }

    // 2. Backend classification & anti-spoofing guard
    var bc = (obj.backendClassification && typeof obj.backendClassification === 'object')
      ? obj.backendClassification
      : null;
    var env = (obj.environment && typeof obj.environment === 'object')
      ? obj.environment
      : {};

    if (!bc) {
      addErr('INVALID_BACKEND', 'Missing backendClassification object.');
    } else {
      var bClass = bc.backendClass;
      if (VALID_BACKEND_CLASSES.indexOf(bClass) === -1) {
        addErr(
          'INVALID_BACKEND',
          'Invalid backendClassification.backendClass "' + String(bClass) +
          '"; expected one of ' + VALID_BACKEND_CLASSES.join(', ') + '.'
        );
      }

      if (obj.realHardwareGpuTested !== undefined && typeof obj.realHardwareGpuTested !== 'boolean') {
        addErr('INVALID_BACKEND', 'realHardwareGpuTested must be a boolean.');
      }

      var claimsHardware = (
        obj.realHardwareGpuTested === true ||
        bClass === 'hardware_gpu' ||
        bc.hardwareGpuMeasured === true ||
        env.backendClass === 'hardware_gpu' ||
        env.hardwareGpuMeasured === true
      );

      // Flag contradiction when backendClass says hardware_gpu while realHardwareGpuTested says false (or vice versa)
      if (bClass === 'hardware_gpu' && obj.realHardwareGpuTested === false) {
        addErr('INCONSISTENT_BACKEND_FLAGS', 'backendClass is "hardware_gpu" but realHardwareGpuTested is false.');
      }
      if (bClass !== 'hardware_gpu' && obj.realHardwareGpuTested === true) {
        addErr(
          'SPOOFED_HARDWARE_BACKEND',
          'realHardwareGpuTested is true while backendClass is "' + String(bClass) + '".'
        );
      }

      // Inspect renderer & vendor strings for software rasterizer spoofing
      var unmaskedRenderer = String(bc.unmaskedRenderer || env.unmaskedRenderer || '').trim();
      var effectiveRenderer = String(bc.effectiveRenderer || env.effectiveRenderer || '').trim();
      var unmaskedVendor = String(bc.unmaskedVendor || env.unmaskedVendor || '').trim();
      var effectiveVendor = String(bc.effectiveVendor || env.effectiveVendor || '').trim();
      var combinedRenderer = (unmaskedRenderer + ' ' + effectiveRenderer).trim();
      var combinedAll = (unmaskedVendor + ' ' + effectiveVendor + ' ' + combinedRenderer).trim();

      if (claimsHardware) {
        var swMatch = combinedAll.match(SOFTWARE_RENDERER_PATTERN);
        if (swMatch) {
          // Anti-spoofing takes priority as errorCode
          errorCode = 'SPOOFED_HARDWARE_BACKEND';
          reasons.unshift(
            'Anti-spoofing guard rejected report: claims hardware GPU (backendClass="' +
            String(bClass) + '", realHardwareGpuTested=' + String(obj.realHardwareGpuTested) +
            ') while renderer/vendor matches software rasterizer "' + swMatch[0] +
            '" ("' + (unmaskedRenderer || effectiveRenderer) + '").'
          );
        } else if (!combinedRenderer || GENERIC_ONLY_RENDERER_PATTERN.test(effectiveRenderer || unmaskedRenderer)) {
          errorCode = 'SPOOFED_HARDWARE_BACKEND';
          reasons.unshift(
            'Anti-spoofing guard rejected report: claims hardware GPU without a non-generic hardware renderer string ("' +
            (effectiveRenderer || unmaskedRenderer) + '").'
          );
        }
      }
    }

    // 3. shaderCompileMs validation
    var scm = (obj.shaderCompileMs && typeof obj.shaderCompileMs === 'object') ? obj.shaderCompileMs : null;
    if (!scm) {
      addErr('INVALID_SHADER_COMPILE', 'Missing shaderCompileMs object.');
    } else {
      if (!isNonNegativeFinite(scm.coldRecompileTotalMs)) {
        addErr('INVALID_SHADER_COMPILE', 'shaderCompileMs.coldRecompileTotalMs must be a finite number >= 0.');
      }
      if (!isNonNegativeFinite(scm.capturedPlayerBootTotalMs)) {
        addErr('INVALID_SHADER_COMPILE', 'shaderCompileMs.capturedPlayerBootTotalMs must be a finite number >= 0.');
      }
      if (scm.totalCompileLinkMs !== undefined && !isNonNegativeFinite(scm.totalCompileLinkMs)) {
        addErr('INVALID_SHADER_COMPILE', 'shaderCompileMs.totalCompileLinkMs must be a finite number >= 0.');
      }
    }

    // 4. All 7 required scenario IDs across BOTH Method A (rAF) and Method B (readPixels sync)
    var rafArr = obj.frameIntervals_raf_continuous;
    var syncArr = obj.frameIntervals_readpixels_sync_h5b_matched;

    if (!Array.isArray(rafArr)) {
      addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_raf_continuous must be an array.');
    }
    if (!Array.isArray(syncArr)) {
      addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_readpixels_sync_h5b_matched must be an array.');
    }

    var rafMap = indexScenarioArray(rafArr);
    var syncMap = indexScenarioArray(syncArr);

    for (var i = 0; i < REQUIRED_SCENARIO_IDS.length; i++) {
      var sid = REQUIRED_SCENARIO_IDS[i];
      var rRow = rafMap[sid];
      if (!rRow) {
        addErr('MISSING_OR_INVALID_SCENARIOS', 'Missing scenario "' + sid + '" in frameIntervals_raf_continuous.');
      } else {
        if (!isPositiveFinite(rRow.p50Ms)) {
          addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_raf_continuous["' + sid + '"].p50Ms must be a finite number > 0.');
        }
        if (!isPositiveFinite(rRow.p95Ms)) {
          addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_raf_continuous["' + sid + '"].p95Ms must be a finite number > 0.');
        }
      }

      var sRow = syncMap[sid];
      if (!sRow) {
        addErr('MISSING_OR_INVALID_SCENARIOS', 'Missing scenario "' + sid + '" in frameIntervals_readpixels_sync_h5b_matched.');
      } else {
        if (!isPositiveFinite(sRow.p50Ms)) {
          addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_readpixels_sync_h5b_matched["' + sid + '"].p50Ms must be a finite number > 0.');
        }
        if (!isPositiveFinite(sRow.p95Ms)) {
          addErr('MISSING_OR_INVALID_SCENARIOS', 'frameIntervals_readpixels_sync_h5b_matched["' + sid + '"].p95Ms must be a finite number > 0.');
        }
      }
    }

    if (reasons.length > 0) {
      return {
        ok: false,
        errorCode: errorCode || 'VALIDATION_FAILED',
        reasons: reasons,
      };
    }

    var dims = parsePhysicalDimensions(obj);
    var peaks = obj.vramAndHandleLifecycle || obj.resourcePeaks || {};
    var effectiveRendererOk = String(bc.effectiveRenderer || bc.unmaskedRenderer || env.effectiveRenderer || '');
    var unmaskedRendererOk = String(bc.unmaskedRenderer || env.unmaskedRenderer || '');

    return {
      ok: true,
      report: obj,
      summary: {
        schemaVersion: EXPECTED_SCHEMA,
        generatedAtIso: obj.generatedAtIso || null,
        backendClass: bc.backendClass,
        realHardwareGpuTested: Boolean(obj.realHardwareGpuTested),
        effectiveVendor: String(bc.effectiveVendor || env.effectiveVendor || ''),
        effectiveRenderer: effectiveRendererOk,
        unmaskedRenderer: unmaskedRendererOk,
        devicePixelRatio: isPositiveFinite(bc.devicePixelRatio) ? bc.devicePixelRatio : (isPositiveFinite(env.devicePixelRatio) ? env.devicePixelRatio : 1),
        hardwareConcurrency: isFiniteNumber(bc.hardwareConcurrency) ? bc.hardwareConcurrency : (isFiniteNumber(env.hardwareConcurrency) ? env.hardwareConcurrency : null),
        timerQuerySupported: Boolean(bc.timerQuerySupported || env.timerQuerySupported),
        canvasPhysicalWidth: dims.width,
        canvasPhysicalHeight: dims.height,
        canvasPhysicalPx: dims.pxLabel,
        pixelCount: dims.pixelCount,
        coldRecompileTotalMs: round3(scm.coldRecompileTotalMs),
        capturedPlayerBootTotalMs: round3(scm.capturedPlayerBootTotalMs),
        totalCompileLinkMs: isNonNegativeFinite(scm.totalCompileLinkMs)
          ? round3(scm.totalCompileLinkMs)
          : round3(scm.coldRecompileTotalMs + scm.capturedPlayerBootTotalMs),
        planetOrbitBootCompileMs: extractPlanetOrbitBootCompileMs(obj),
        peakGpuHandles: isNonNegativeFinite(peaks.peakGpuHandles) ? peaks.peakGpuHandles : null,
        peakEstimatedVramMb: isNonNegativeFinite(peaks.peakEstimatedVramMb) ? round2(peaks.peakEstimatedVramMb) : null,
        scenarioCount: REQUIRED_SCENARIO_IDS.length,
      },
    };
  }

  function extractScenarioMetrics(rafRow, syncRow) {
    var tq = (rafRow && rafRow.gpuTimerQuery && typeof rafRow.gpuTimerQuery === 'object')
      ? rafRow.gpuTimerQuery
      : { supported: false };
    var tqAvail = isNonNegativeFinite(tq.availableCount) ? tq.availableCount : 0;
    var tqHasData = Boolean(tq.supported && tqAvail > 0 && isNonNegativeFinite(tq.gpuP50Ms));

    return {
      rafP50Ms: round3(rafRow.p50Ms),
      rafP95Ms: round3(rafRow.p95Ms),
      rafP99Ms: isFiniteNumber(rafRow.p99Ms) ? round3(rafRow.p99Ms) : null,
      rafMeanMs: isFiniteNumber(rafRow.meanMs) ? round3(rafRow.meanMs) : null,
      rafEstFpsP50: isFiniteNumber(rafRow.estFpsP50) ? round2(rafRow.estFpsP50) : round2(1000.0 / Math.max(0.01, rafRow.p50Ms)),
      rafDraws: isFiniteNumber(rafRow.totalDraws) ? rafRow.totalDraws : (rafRow.draws ? rafRow.draws.total : 0),
      gpuTimerSupported: Boolean(tq.supported),
      gpuTimerAvailableCount: tqAvail,
      gpuTimerQueryCountIssued: isNonNegativeFinite(tq.queryCountIssued) ? tq.queryCountIssued : 0,
      gpuTimerDisjoint: Boolean(tq.disjointDetected),
      gpuP50Ms: tqHasData ? round3(tq.gpuP50Ms) : null,
      gpuP95Ms: (tqHasData && isNonNegativeFinite(tq.gpuP95Ms)) ? round3(tq.gpuP95Ms) : null,
      gpuMeanMs: (tqHasData && isNonNegativeFinite(tq.gpuMeanMs)) ? round3(tq.gpuMeanMs) : null,
      syncP50Ms: round3(syncRow.p50Ms),
      syncP95Ms: round3(syncRow.p95Ms),
      syncMeanMs: isFiniteNumber(syncRow.meanMs) ? round3(syncRow.meanMs) : null,
      syncEstFpsP50: isFiniteNumber(syncRow.estFpsP50) ? round2(syncRow.estFpsP50) : round2(1000.0 / Math.max(0.01, syncRow.p50Ms)),
      syncDraws: isFiniteNumber(syncRow.totalDraws) ? syncRow.totalDraws : (syncRow.draws ? syncRow.draws.total : 0),
    };
  }

  function computeSideRingAutoOverhead(rafMap, syncMap) {
    var rafOff = rafMap.tier3_crossing_t4p8_ringOff;
    var rafAuto = rafMap.tier3_crossing_t4p8_ringAuto;
    var syncOff = syncMap.tier3_crossing_t4p8_ringOff;
    var syncAuto = syncMap.tier3_crossing_t4p8_ringAuto;

    var offM = extractScenarioMetrics(rafOff, syncOff);
    var autoM = extractScenarioMetrics(rafAuto, syncAuto);

    var deltaSyncMs = round3(autoM.syncP50Ms - offM.syncP50Ms);
    var deltaSyncPct = offM.syncP50Ms > 0 ? round2((deltaSyncMs / offM.syncP50Ms) * 100.0) : 0;

    var deltaRafMs = round3(autoM.rafP50Ms - offM.rafP50Ms);
    var deltaRafPct = offM.rafP50Ms > 0 ? round2((deltaRafMs / offM.rafP50Ms) * 100.0) : 0;

    var deltaGpuTimerMs = null;
    var deltaGpuTimerPct = null;
    if (offM.gpuP50Ms !== null && autoM.gpuP50Ms !== null) {
      deltaGpuTimerMs = round3(autoM.gpuP50Ms - offM.gpuP50Ms);
      deltaGpuTimerPct = offM.gpuP50Ms > 0 ? round2((deltaGpuTimerMs / offM.gpuP50Ms) * 100.0) : 0;
    }

    return {
      ringOffSyncP50Ms: offM.syncP50Ms,
      ringAutoSyncP50Ms: autoM.syncP50Ms,
      deltaSyncMs: deltaSyncMs,
      deltaSyncPct: deltaSyncPct,
      ringOffRafP50Ms: offM.rafP50Ms,
      ringAutoRafP50Ms: autoM.rafP50Ms,
      deltaRafMs: deltaRafMs,
      deltaRafPct: deltaRafPct,
      ringOffGpuTimerP50Ms: offM.gpuP50Ms,
      ringAutoGpuTimerP50Ms: autoM.gpuP50Ms,
      deltaGpuTimerMs: deltaGpuTimerMs,
      deltaGpuTimerPct: deltaGpuTimerPct,
      gpuTimerAvailableCountOff: offM.gpuTimerAvailableCount,
      gpuTimerAvailableCountAuto: autoM.gpuTimerAvailableCount,
      drawsOffSync: offM.syncDraws,
      drawsAutoSync: autoM.syncDraws,
      drawsMatched: offM.syncDraws === autoM.syncDraws && offM.rafDraws === autoM.rafDraws,
    };
  }

  /**
   * Side-by-side comparison of two validated `h5c_gpu_bench_report_v1` reports
   * (typically SwiftShader baseline vs real hardware GPU imported archive).
   */
  function compareReports(baselineReport, importedReport) {
    var vBase = validateBenchReport(baselineReport);
    if (!vBase.ok) {
      return {
        ok: false,
        failedSide: 'baseline',
        errorCode: vBase.errorCode,
        reasons: vBase.reasons.map(function (r) { return '[baseline] ' + r; }),
      };
    }

    var vImp = validateBenchReport(importedReport);
    if (!vImp.ok) {
      return {
        ok: false,
        failedSide: 'imported',
        errorCode: vImp.errorCode,
        reasons: vImp.reasons.map(function (r) { return '[imported] ' + r; }),
      };
    }

    var baseObj = vBase.report;
    var impObj = vImp.report;
    var baseSum = vBase.summary;
    var impSum = vImp.summary;

    var baseRafMap = indexScenarioArray(baseObj.frameIntervals_raf_continuous);
    var baseSyncMap = indexScenarioArray(baseObj.frameIntervals_readpixels_sync_h5b_matched);
    var impRafMap = indexScenarioArray(impObj.frameIntervals_raf_continuous);
    var impSyncMap = indexScenarioArray(impObj.frameIntervals_readpixels_sync_h5b_matched);

    var pixelCountRatioExact = impSum.pixelCount / Math.max(1, baseSum.pixelCount);
    var pixelCountRatio = round2(pixelCountRatioExact);

    var scenarios = [];
    var scenariosById = {};
    var syncSpeedups = [];
    var pixelNormSpeedups = [];

    for (var i = 0; i < REQUIRED_SCENARIO_IDS.length; i++) {
      var sid = REQUIRED_SCENARIO_IDS[i];
      var bRaf = baseRafMap[sid];
      var bSync = baseSyncMap[sid];
      var iRaf = impRafMap[sid];
      var iSync = impSyncMap[sid];

      var bM = extractScenarioMetrics(bRaf, bSync);
      var iM = extractScenarioMetrics(iRaf, iSync);

      var syncSpeedupX = round2(bM.syncP50Ms / Math.max(0.001, iM.syncP50Ms));
      var pixelNormSpeedupX = round2(syncSpeedupX * pixelCountRatioExact);
      var rafSpeedupX = round2(bM.rafP50Ms / Math.max(0.001, iM.rafP50Ms));

      syncSpeedups.push(syncSpeedupX);
      pixelNormSpeedups.push(pixelNormSpeedupX);

      var row = {
        scenarioId: sid,
        shortLabel: SCENARIO_SHORT_LABELS[sid] || sid,
        label: (iRaf && iRaf.label) || (bRaf && bRaf.label) || sid,
        tier: (iRaf && iRaf.tier) || (bRaf && bRaf.tier) || '',
        baseline: bM,
        imported: iM,
        syncSpeedupX: syncSpeedupX,
        pixelNormSpeedupX: pixelNormSpeedupX,
        rafSpeedupX: rafSpeedupX,
      };
      scenarios.push(row);
      scenariosById[sid] = row;
    }

    var shaderCompileComparison = {
      baseline: {
        capturedPlayerBootTotalMs: baseSum.capturedPlayerBootTotalMs,
        coldRecompileTotalMs: baseSum.coldRecompileTotalMs,
        totalCompileLinkMs: baseSum.totalCompileLinkMs,
        planetOrbitBootCompileMs: baseSum.planetOrbitBootCompileMs,
      },
      imported: {
        capturedPlayerBootTotalMs: impSum.capturedPlayerBootTotalMs,
        coldRecompileTotalMs: impSum.coldRecompileTotalMs,
        totalCompileLinkMs: impSum.totalCompileLinkMs,
        planetOrbitBootCompileMs: impSum.planetOrbitBootCompileMs,
      },
      deltaCapturedBootMs: round3(impSum.capturedPlayerBootTotalMs - baseSum.capturedPlayerBootTotalMs),
      deltaColdRecompileMs: round3(impSum.coldRecompileTotalMs - baseSum.coldRecompileTotalMs),
      deltaPlanetOrbitBootMs: (impSum.planetOrbitBootCompileMs !== null && baseSum.planetOrbitBootCompileMs !== null)
        ? round3(impSum.planetOrbitBootCompileMs - baseSum.planetOrbitBootCompileMs)
        : null,
    };

    var pairedRingAutoComparison = {
      baseline: computeSideRingAutoOverhead(baseRafMap, baseSyncMap),
      imported: computeSideRingAutoOverhead(impRafMap, impSyncMap),
    };

    var hardwareCoverage = {
      rtx3050_laptop_dgpu: 'MEASURED (2560x1313 @ 170Hz)',
      swiftshader_cpu: 'MEASURED (1280x720)',
      integrated_gpu: '未测',
      apple_silicon: '未测',
      mobile_gpu: '未测',
      non_chromium_browsers: '未测',
    };

    return {
      ok: true,
      schema: 'h5d_gpu_bench_compare_v1',
      comparedAtIso: new Date().toISOString(),
      baseline: baseSum,
      imported: impSum,
      resolutionScaling: {
        baselinePx: baseSum.canvasPhysicalPx,
        baselinePixelCount: baseSum.pixelCount,
        importedPx: impSum.canvasPhysicalPx,
        importedPixelCount: impSum.pixelCount,
        pixelCountRatio: pixelCountRatio,
        pixelCountRatioExact: round4(pixelCountRatioExact),
      },
      shaderCompileComparison: shaderCompileComparison,
      scenarios: scenarios,
      scenariosById: scenariosById,
      pairedRingAutoComparison: pairedRingAutoComparison,
      speedupSummary: {
        minSyncSpeedupX: round2(Math.min.apply(null, syncSpeedups)),
        maxSyncSpeedupX: round2(Math.max.apply(null, syncSpeedups)),
        medianSyncSpeedupX: round2(medianOf(syncSpeedups)),
        minPixelNormSpeedupX: round2(Math.min.apply(null, pixelNormSpeedups)),
        maxPixelNormSpeedupX: round2(Math.max.apply(null, pixelNormSpeedups)),
        medianPixelNormSpeedupX: round2(medianOf(pixelNormSpeedups)),
      },
      hardwareCoverage: hardwareCoverage,
      coverageSummaryZh: '已测: RTX 3050 独显 (2560×1313 @ 170Hz) + SwiftShader CPU (1280×720) | 未测: 核显 / Apple Silicon / 移动端 / 非 Chromium 浏览器',
    };
  }

  /**
   * Run the unmodified `H5cGpuBench.runSuite(player, opts)` while preserving 100% forward-compatible
   * `schemaVersion: 'h5c_gpu_bench_report_v1'`, and attach `h5dDiagnostics`.
   */
  async function runH5dBenchSuite(player, opts) {
    var benchLib = (root && root.H5cGpuBench) || (typeof window !== 'undefined' ? window.H5cGpuBench : null);
    if (!benchLib || typeof benchLib.runSuite !== 'function') {
      throw new Error('H5dBenchCompare.runH5dBenchSuite: window.H5cGpuBench must be loaded first');
    }

    var report = await benchLib.runSuite(player, opts);

    var parallelShaderCompile = (typeof player.getParallelShaderCompileInfo === 'function')
      ? player.getParallelShaderCompileInfo()
      : null;

    var tier2ColdEntryBreakdown = (typeof player.getTier2Breakdown === 'function')
      ? player.getTier2Breakdown()
      : null;

    var facilityBuildState = (typeof player.getFacilityBuildState === 'function')
      ? player.getFacilityBuildState()
      : null;

    var tel = (typeof player.getH5dTelemetry === 'function')
      ? player.getH5dTelemetry()
      : ((typeof player.getH5cTelemetry === 'function') ? player.getH5cTelemetry() : null);

    var coastAssetPack = {
      tier: (tel && tel.coastQualityTier) || (player.h5dState && player.h5dState.coastQualityTier) || 'C',
      resolution: (tel && tel.coastActiveResolution) || '720p',
      hero1080pRequested: Boolean((tel && tel.coastHero1080p) || (player.h5dState && player.h5dState.coastHero1080p)),
      packId: (tel && tel.coastAssetPackId) || (player.coastAssetPack && player.coastAssetPack.pack_id) || '',
      grade: (tel && tel.coastAssetGrade) || (player.coastAssetPack && player.coastAssetPack.grade) || '',
      gradeLabel: (tel && tel.coastAssetGradeLabel) || (player.coastAssetPack && player.coastAssetPack.grade_label) || '',
      activeShot: (tel && tel.coastShot) || (player.h5cState && player.h5cState.coastShot) || 'coast_establishing',
      activeDeckState: (facilityBuildState && facilityBuildState.coastDeckState) || 'base_18_5m',
      coast1080pDownloadBytes: (tel && typeof tel.coast1080pDownloadBytes === 'number') ? tel.coast1080pDownloadBytes : 0,
      released1080pTexCount: (tel && typeof tel.released1080pTexCount === 'number') ? tel.released1080pTexCount : 0,
    };

    report.h5dDiagnostics = {
      extensionVersion: 'h5d_diagnostics_v1',
      parallelShaderCompile: parallelShaderCompile,
      tier2ColdEntryBreakdown: tier2ColdEntryBreakdown,
      facilityBuildState: facilityBuildState,
      coastAssetPack: coastAssetPack,
    };

    if (Array.isArray(report.honestyNotes)) {
      report.honestyNotes.push(
        'H5d COAST & DIAGNOSTICS: Active Tier 0 Coast pack "' + coastAssetPack.packId +
        '" (Tier ' + coastAssetPack.tier + ' · ' + coastAssetPack.resolution +
        ', deck=' + coastAssetPack.activeDeckState + ', orbitCladding=' +
        ((facilityBuildState && facilityBuildState.orbitCladdingState) || 'default_ceramic') +
        '); KHR_parallel_shader_compile=' + Boolean(parallelShaderCompile && parallelShaderCompile.supported) +
        '; Tier 2 4-phase cold-entry breakdown measured=' + Boolean(tier2ColdEntryBreakdown && tier2ColdEntryBreakdown.measured) + '.'
      );
    }

    return report;
  }

  return {
    EXPECTED_SCHEMA: EXPECTED_SCHEMA,
    VALID_BACKEND_CLASSES: VALID_BACKEND_CLASSES,
    REQUIRED_SCENARIO_IDS: REQUIRED_SCENARIO_IDS,
    SCENARIO_SHORT_LABELS: SCENARIO_SHORT_LABELS,
    validateBenchReport: validateBenchReport,
    compareReports: compareReports,
    runH5dBenchSuite: runH5dBenchSuite,
  };
});
